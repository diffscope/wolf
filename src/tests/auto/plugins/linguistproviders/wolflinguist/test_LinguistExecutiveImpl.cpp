#include <atomic>
#include <chrono>
#include <condition_variable>
#include <filesystem>
#include <fstream>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <utility>

#include <stdcorelib/support/json.h>

#include <synthrt/Core/ContribImportBinding.h>
#include <synthrt/SVS/InferenceInterpreter.h>
#include <synthrt/SVS/InferenceInterpreterPlugin.h>

#include <wolflinguist/LinguistExecutiveImpl.h>

#include <wolf/Api/Inferences/G2p/1/G2pApiL1.h>

#include <executiveutil/ExecutiveBase.h>

#define BOOST_TEST_MAIN
#include "TestSupport.h"

namespace G2pApi = wolf::Api::G2p::L1;
namespace LinguistApi = wolf::Api::Linguist::L1;
namespace fs = std::filesystem;

namespace {

    // State shared with the G2P executive of the pausable test backend. The executive blocks
    // inside claimStart() until the test releases it, which puts the stop request exactly in the
    // interval between the parent's stop check and the child's start().
    struct ClaimGate {
        std::mutex mutex;
        std::condition_variable changed;
        bool pause = false;
        bool entered = false;
        bool released = false;
        std::atomic<int> runs{0};

        void arm() {
            std::lock_guard<std::mutex> guard(mutex);
            pause = true;
            entered = false;
            released = false;
            runs.store(0, std::memory_order_relaxed);
        }

        void disarm() {
            std::lock_guard<std::mutex> guard(mutex);
            pause = false;
            released = true;
        }
    };

    ClaimGate g_claimGate;

    class PausableG2pExecutive
        : public wolf::ExecutiveBase<G2pApi::Executive, G2pApi::StartInput, G2pApi::Result> {
    public:
        explicit PausableG2pExecutive(srt::InferenceSpec &spec) : ExecutiveBase(spec) {
        }

        ~PausableG2pExecutive() {
            (void) quit();
            (void) wait();
        }

        void claimStart() noexcept override {
            ExecutiveBase::claimStart();
            std::unique_lock<std::mutex> lock(g_claimGate.mutex);
            if (!g_claimGate.pause) {
                return;
            }
            g_claimGate.entered = true;
            g_claimGate.changed.notify_all();
            g_claimGate.changed.wait(lock, [] { return g_claimGate.released; });
        }

        srt::Expected<void> initialize(const G2pApi::InitArgs &) override {
            return {};
        }

    protected:
        Batch runBatch(const G2pApi::StartInput &input) override {
            g_claimGate.runs.fetch_add(1, std::memory_order_relaxed);
            auto result = std::make_unique<G2pApi::Result>();
            result->words.reserve(input.lyrics.size());
            for (const auto &lyric : input.lyrics) {
                G2pApi::WordOutput word;
                word.mode = G2pApi::Mode::Copy;
                word.pronunciation = lyric;
                result->words.push_back(std::move(word));
            }
            return result;
        }
    };

    class PausableConfiguration : public srt::ContribConfiguration {
    public:
        PausableConfiguration()
            : ContribConfiguration(srt::ContribContractTriplet(G2pApi::Contract.interfaceId(),
                                                               G2pApi::Contract.level(),
                                                               "stub-pausable")) {
        }
    };

    class PausableG2pInterpreter final : public srt::InferenceInterpreter {
    public:
        srt::Expected<std::unique_ptr<srt::ContribExports>>
            createExports(const srt::ContribSpec &) const override {
            auto exports = std::make_unique<G2pApi::Exports>();
            exports->languages.push_back({"zxx", "passthrough"});
            exports->openSet = true;
            return std::unique_ptr<srt::ContribExports>(exports.release());
        }

        srt::Expected<std::unique_ptr<srt::ContribConfiguration>>
            createConfiguration(const srt::ContribSpec &) const override {
            return std::make_unique<PausableConfiguration>();
        }

        srt::Expected<std::unique_ptr<srt::ContribImportOptions>>
            createImportOptions(const srt::ContribSpec &, const srt::JsonValue &) const override {
            return std::make_unique<G2pApi::ImportOptions>();
        }

        srt::Expected<std::unique_ptr<srt::InferenceExecutive>>
            createInference(srt::InferenceSpec &spec, const srt::ContribImportOptions &,
                            const srt::InferenceRuntimeOptions &) override {
            return std::unique_ptr<srt::InferenceExecutive>(new PausableG2pExecutive(spec));
        }
    };

    class PausableG2pPlugin final : public srt::InferenceInterpreterPlugin {
    public:
        srt::Expected<std::unique_ptr<srt::ContribInterpreter>>
            create(const srt::ContribContractTriplet &triplet) override {
            if (triplet != srt::ContribContractTriplet(G2pApi::Contract.interfaceId(),
                                                       G2pApi::Contract.level(),
                                                       "stub-pausable")) {
                return srt::Error(srt::Error::InvalidArgument,
                                  "unsupported contract: " + triplet.toString());
            }
            return std::unique_ptr<srt::ContribInterpreter>(new PausableG2pInterpreter());
        }
    };

    stdc::json::Value pausableMetadata() {
        return stdc::json::Object{
            {"name", "wolftestpausable"},
            {"interpreters",
             stdc::json::Array{stdc::json::Object{
                 {"interface", G2pApi::Contract.interfaceId()},
                 {"level", G2pApi::Contract.level()},
                 {"variant", "stub-pausable"},
             }}},
        };
    }

    STDC_EXPORT_STATIC_PLUGIN(PausableG2pPlugin, srt::InferenceInterpreterPlugin::IID,
                              pausableMetadata())

}

BOOST_AUTO_TEST_CASE(executive_uses_bound_language_and_converts_through_owned_children) {
    LoadedTree tree;
    wolf::LinguistExecutiveImpl executive(tree.linguist());
    BOOST_CHECK_EQUAL(executive.binding().language, "zxx");
    BOOST_CHECK(!executive.g2pContribution().contributionId().empty());
    wolf::Api::Linguist::L1::ConvertInput input;
    input.depth = wolf::Api::Linguist::L1::Depth::Pronunciation;
    input.words.push_back({"word", std::nullopt, std::nullopt});
    auto result = executive.start(input);
    BOOST_REQUIRE(result);
    BOOST_REQUIRE_EQUAL(result.value()->words.size(), 1u);
    BOOST_CHECK(!result.value()->words[0].pronunciation.empty());
    BOOST_CHECK(executive.state() == srt::ITask::Succeeded);
    BOOST_REQUIRE(executive.waitForFinished());
}

// A stop request that arrives after the parent has checked its stop flag and before the child
// stage starts must not be lost. The child is idle and unclaimed at that moment, so without the
// start claim its stop() would be dropped and the stage would run its whole batch. The test
// backend blocks inside claimStart() to hold the parent in that interval, and the stage must
// never enter runBatch().
BOOST_AUTO_TEST_CASE(executive_claims_a_stage_start_before_checking_for_stop) {
    const auto root = fs::temp_directory_path() / "wolf-linguist-claim";
    fs::remove_all(root);
    fs::create_directories(root);
    const auto fixture = wolf::test::fixtureRoot();
    fs::copy(fixture / "singer-zxx", root / "singer-zxx", fs::copy_options::recursive);
    fs::copy(fixture / "wolf-lang-zxx", root / "wolf-lang-zxx", fs::copy_options::recursive);
    std::ofstream(root / "wolf-lang-zxx" / "inferences" / "zxx-g2p" / "inference.json") << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "stub-pausable",
    "exports": { "languages": [ { "language": "zxx", "scheme": "passthrough" } ] },
    "configuration": {}
})";

    srt::SynthUnit unit;
    wolf::test::configure(unit, {root});
    auto package = wolf::test::load(unit, root / "singer-zxx");
    auto *singer = package.contribution("singer", "s")->as<srt::SingerSpec>();
    BOOST_REQUIRE(singer != nullptr);
    auto imported = singer->findImport("lang/passthrough");
    BOOST_REQUIRE(imported);
    BOOST_REQUIRE(imported->binding());
    auto &linguist = *imported->binding()->target().as<wolf::LinguistSpec>();

    g_claimGate.arm();
    wolf::LinguistExecutiveImpl executive(linguist);
    LinguistApi::ConvertInput input;
    input.depth = LinguistApi::Depth::Pronunciation;
    input.words.push_back({"word", std::nullopt, std::nullopt});

    std::unique_ptr<LinguistApi::ConvertResult> converted;
    std::string failure;
    std::thread runner([&] {
        auto result = executive.start(input);
        if (result) {
            converted = result.take();
        } else {
            failure = result.error().toString();
        }
    });
    bool entered = false;
    {
        std::unique_lock<std::mutex> lock(g_claimGate.mutex);
        entered = g_claimGate.changed.wait_for(lock, std::chrono::seconds(10),
                                               [] { return g_claimGate.entered; });
    }
    if (!entered) {
        {
            std::lock_guard<std::mutex> guard(g_claimGate.mutex);
            g_claimGate.released = true;
            g_claimGate.changed.notify_all();
        }
        runner.join();
        g_claimGate.disarm();
    }
    BOOST_REQUIRE_MESSAGE(entered, "the stage did not enter its claim window");
    (void) executive.stop();
    {
        std::lock_guard<std::mutex> guard(g_claimGate.mutex);
        g_claimGate.released = true;
        g_claimGate.changed.notify_all();
    }
    runner.join();
    g_claimGate.disarm();

    BOOST_CHECK_MESSAGE(failure.empty(), failure);
    BOOST_REQUIRE(converted != nullptr);
    BOOST_CHECK(executive.state() == srt::ITask::Canceled);
    BOOST_CHECK_EQUAL(g_claimGate.runs.load(std::memory_order_relaxed), 0);
    BOOST_REQUIRE_EQUAL(converted->words.size(), 1u);
    BOOST_CHECK(converted->words[0].pronunciation.empty());
    BOOST_REQUIRE(executive.waitForFinished());

    fs::remove_all(root);
}
