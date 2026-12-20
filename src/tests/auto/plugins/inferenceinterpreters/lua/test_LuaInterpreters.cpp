#include <chrono>
#include <filesystem>
#include <fstream>
#include <memory>
#include <thread>
#include <string>
#include <vector>

#include <synthrt/Core/PackageHandle.h>
#include <synthrt/Core/SynthUnit.h>
#include <synthrt/SVS/InferenceInterpreterPlugin.h>

#include <wolf/Api/Inferences/Onset/1/OnsetApiL1.h>
#include <wolf/Api/Inferences/S2p/1/S2pApiL1.h>
#include <wolf/Linguist/LinguistContrib.h>

#include <lua/LuaInterpreters.h>

#define BOOST_TEST_MAIN
#include <boost/test/unit_test.hpp>

#include "TestSupport.h"

namespace fs = std::filesystem;
namespace S2pApi = wolf::Api::S2p::L1;
namespace OnsetApi = wolf::Api::Onset::L1;

namespace {

    // The plugin of the library, registered statically so that the package loads the interpreters
    // that this test links.
    class LuaPlugin final : public srt::InferenceInterpreterPlugin {
    public:
        srt::Expected<std::unique_ptr<srt::ContribInterpreter>>
            create(const srt::ContribContractTriplet &triplet) override {
            if (triplet.variant() != wolf::lua::S2pTriplet.variant()) {
                return srt::Error(srt::Error::InvalidArgument,
                                  "unsupported variant: " + triplet.variant());
            }
            if (triplet.interfaceId() == S2pApi::Contract.interfaceId() &&
                triplet.level() == S2pApi::Contract.level()) {
                return std::unique_ptr<srt::ContribInterpreter>(new wolf::lua::S2pInterpreter());
            }
            if (triplet.interfaceId() == OnsetApi::Contract.interfaceId() &&
                triplet.level() == OnsetApi::Contract.level()) {
                return std::unique_ptr<srt::ContribInterpreter>(new wolf::lua::OnsetInterpreter());
            }
            return srt::Error(srt::Error::InvalidArgument, "unsupported scripted contract");
        }
    };

    STDC_EXPORT_STATIC_PLUGIN(LuaPlugin, srt::InferenceInterpreterPlugin::IID,
                              wolf::test::readPluginManifest(WOLF_TEST_PLUGIN_MANIFEST))

    // Writes a single-module package around \a script and returns its directory, so that the
    // variant is exercised through the loader rather than through the sandbox directly.
    fs::path writePackage(const std::string &name, const std::string &contract,
                          const std::string &script) {
        const auto root = fs::temp_directory_path() / ("wolf-lua-" + name);
        fs::remove_all(root);
        fs::create_directories(root / "inferences" / "m");

        std::ofstream(root / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-lua-)" << name << R"(",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "m", "path": "./inferences/m/inference.json" } ] }
})";
        std::ofstream(root / "inferences" / "m" / "inference.json") << R"({
    "interface": "org.openvpi.wolf.inference.)" << contract << R"(",
    "level": 1,
    "variant": "lua",
    "configuration": { "file": "script.lua" }
})";
        std::ofstream(root / "inferences" / "m" / "script.lua") << script;
        return root;
    }

    srt::Expected<srt::PackageHandle> load(srt::SynthUnit &unit, const fs::path &package) {
        wolf::test::configure(unit, {});
        return unit.openPackage(package, srt::SynthUnit::Load);
    }

    std::vector<std::string> convert(srt::PackageHandle &handle, const std::string &pronunciation) {
        auto *spec = handle.contribution("inference", "m")->as<srt::InferenceSpec>();
        S2pApi::ImportOptions options{};
        S2pApi::RuntimeOptions runtime{};
        auto executive = spec->createInference(options, runtime);
        BOOST_REQUIRE(executive);

        S2pApi::StartInput input;
        input.pronunciations.push_back(pronunciation);
        auto result = static_cast<S2pApi::Executive *>(executive->get())->start(input);
        BOOST_REQUIRE(result);
        auto phonemes = (*result)->phonemes.front();
        executive->reset();
        return phonemes;
    }

    std::vector<bool> mark(srt::PackageHandle &handle, const std::vector<std::string> &phonemes) {
        auto *spec = handle.contribution("inference", "m")->as<srt::InferenceSpec>();
        OnsetApi::ImportOptions options{};
        OnsetApi::RuntimeOptions runtime{};
        auto executive = spec->createInference(options, runtime);
        BOOST_REQUIRE(executive);

        OnsetApi::StartInput input;
        input.phonemes.push_back(phonemes);
        auto result = static_cast<OnsetApi::Executive *>(executive->get())->start(input);
        BOOST_REQUIRE(result);
        auto onsets = (*result)->onsets.front();
        executive->reset();
        return onsets;
    }

}

BOOST_AUTO_TEST_SUITE(test_LuaInterpreters)

// Checks that the S2P script converts a pronunciation into a list of phonemes.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_ScriptedS2p) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("s2p", "S2P", R"(
function s2p(pronunciation)
    local out = {}
    for piece in string.gmatch(pronunciation, "[^%s]+") do
        out[#out + 1] = piece
    end
    return out
end
)"));
    if (!handle) {
        BOOST_FAIL("the scripted S2P should have loaded: " + handle.error().toString());
    }
    const auto phonemes = convert(*handle, " zh ong ");
    BOOST_REQUIRE_EQUAL(phonemes.size(), 2u);
    BOOST_CHECK_EQUAL(phonemes[0], "zh");
    BOOST_CHECK_EQUAL(phonemes[1], "ong");
}

// Checks that the Onset script marks positions and returns one flag per input phoneme.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_ScriptedOnset) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("onset", "Onset", R"(
local vowels = { a = true, o = true, i = true }
function markonset(phonemes)
    local out = {}
    for i = 1, #phonemes do
        out[i] = not vowels[phonemes[i]]
    end
    return out
end
)"));
    if (!handle) {
        BOOST_FAIL("the scripted Onset should have loaded: " + handle.error().toString());
    }
    const auto onsets = mark(*handle, {"zh", "o", "n"});
    BOOST_REQUIRE_EQUAL(onsets.size(), 3u);
    BOOST_CHECK(onsets[0]);
    BOOST_CHECK(!onsets[1]);
    BOOST_CHECK(onsets[2]);
}

// LuaJIT implements Lua 5.1, which has no utf8 library, so the sandbox supplies the library.
// Without it, a script could not iterate over non-ASCII input.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_SuppliesUtf8) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("utf8", "S2P", R"(
function s2p(pronunciation)
    local out = {}
    for _, code in utf8.codes(pronunciation) do
        out[#out + 1] = utf8.char(code)
    end
    out[#out + 1] = tostring(utf8.len(pronunciation))
    return out
end
)"));
    if (!handle) {
        BOOST_FAIL("the script should have loaded: " + handle.error().toString());
    }
    // Three characters, two of which are outside ASCII.
    const auto phonemes = convert(*handle, "a\xE4\xB8\xAD\xC3\xA9");
    BOOST_REQUIRE_EQUAL(phonemes.size(), 4u);
    BOOST_CHECK_EQUAL(phonemes[0], "a");
    BOOST_CHECK_EQUAL(phonemes[1], "\xE4\xB8\xAD");
    BOOST_CHECK_EQUAL(phonemes[2], "\xC3\xA9");
    BOOST_CHECK_EQUAL(phonemes[3], "3");
}

BOOST_AUTO_TEST_CASE(test_LuaInterpreters_Utf8LenAndCharFollowTheStandard) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("utf8-bounds", "S2P", R"(
function s2p(pronunciation)
    local out = {}
    out[#out + 1] = tostring(utf8.len(pronunciation, 2))
    out[#out + 1] = tostring(utf8.len(pronunciation, 2, 4))
    out[#out + 1] = tostring(utf8.len(pronunciation, -2))
    out[#out + 1] = tostring(utf8.codepoint(pronunciation, -2))
    out[#out + 1] = tostring(pcall(utf8.char, -1))
    out[#out + 1] = tostring(pcall(utf8.char, 0x110000))
    out[#out + 1] = tostring(pcall(utf8.char, 0xD800))
    out[#out + 1] = tostring(utf8.char(0x10FFFF):len() == 4)
    return out
end
)"));
    if (!handle) {
        BOOST_FAIL("the script should have loaded: " + handle.error().toString());
    }
    const auto phonemes = convert(*handle, "a\xE4\xB8\xAD\xC3\xA9");
    const std::vector<std::string> expected = {"2",     "1",     "1",     "233",
                                               "false", "false", "false", "true"};
    BOOST_CHECK(phonemes == expected);
}

// utf8.offset with n == 0 resolves to the start of the character that contains the byte at
// position i, as the standard library does. A continuation byte therefore steps back to its
// leading byte.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_Utf8OffsetResolvesCharacterStarts) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("utf8-offset", "S2P", R"(
function s2p(pronunciation)
    local out = {}
    for position = 1, #pronunciation + 1 do
        out[#out + 1] = tostring(utf8.offset(pronunciation, 0, position))
    end
    return out
end
)"));
    if (!handle) {
        BOOST_FAIL("the script should have loaded: " + handle.error().toString());
    }
    // One ASCII byte, a three-byte character, and a two-byte character, for six bytes in all.
    const auto phonemes = convert(*handle, "a\xE4\xB8\xAD\xC3\xA9");
    BOOST_REQUIRE_EQUAL(phonemes.size(), 7u);
    const std::vector<std::string> expected = {"1", "2", "2", "2", "5", "5", "7"};
    BOOST_CHECK(phonemes == expected);
}

// The iterator of the utf8 library stands in for the standard one, so a position the script hands
// it must be handled the way the standard library handles it: a position at or before the start
// restarts the iteration, and a position past the text ends it. The decoder must clamp a negative
// position, which would otherwise become a huge offset.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_ClampsTheUtf8IteratorPosition) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("utf8-position", "S2P", R"(
function s2p(pronunciation)
    local iterator, text = utf8.codes(pronunciation)
    local out = {}
    -- Before the start: the first character is returned again, as position and code point.
    local position, code = iterator(text, -1)
    out[#out + 1] = tostring(position) .. ":" .. tostring(code)
    -- Past the text: the iteration ends and returns nothing at all.
    out[#out + 1] = tostring(#{ iterator(text, #text + 1) })
    out[#out + 1] = tostring(#{ iterator(text, 4096) })
    return out
end
)"));
    if (!handle) {
        BOOST_FAIL("the script should have loaded: " + handle.error().toString());
    }
    // One character of three bytes, so that a position of one is inside the text.
    const auto phonemes = convert(*handle, "\xE4\xB8\xAD");
    BOOST_REQUIRE_EQUAL(phonemes.size(), 3u);
    BOOST_CHECK_EQUAL(phonemes[0], "1:20013");
    BOOST_CHECK_EQUAL(phonemes[1], "0");
    BOOST_CHECK_EQUAL(phonemes[2], "0");
}

// A language package is data. The sandbox removes every facility for accessing resources outside
// the process, so none of those globals is visible to a script.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_RemovesTheWayOut) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("sandbox", "S2P", R"(
function s2p(pronunciation)
    local reachable = {}
    for _, name in ipairs({"io", "os", "debug", "package", "require", "dofile", "loadfile",
                           "load", "loadstring"}) do
        if _G[name] ~= nil then
            reachable[#reachable + 1] = name
        end
    end
    return reachable
end
)"));
    if (!handle) {
        BOOST_FAIL("the script should have loaded: " + handle.error().toString());
    }
    const auto reachable = convert(*handle, "");
    std::string leaked;
    for (const auto &name : reachable) {
        leaked += (leaked.empty() ? "" : ", ") + name;
    }
    BOOST_CHECK_MESSAGE(reachable.empty(), "still reachable: " + leaked);
}

// A script that does not compile, or that does not define the function required by the contract,
// fails the package load rather than the first conversion that uses the script.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_RejectsBrokenScripts) {
    {
        srt::SynthUnit unit;
        auto handle = load(unit, writePackage("broken", "S2P", "function s2p( end\n"));
        BOOST_REQUIRE(!handle);
        BOOST_CHECK(handle.error().toString().find("does not compile") != std::string::npos);
    }
    {
        srt::SynthUnit unit;
        auto handle = load(unit, writePackage("empty", "S2P", "local x = 1\n"));
        BOOST_REQUIRE(!handle);
        BOOST_CHECK(handle.error().toString().find("no global function") != std::string::npos);
    }
    {
        srt::SynthUnit unit;
        auto handle =
            load(unit, writePackage("wrongname", "Onset", "function s2p(p) return {} end\n"));
        BOOST_REQUIRE(!handle);
        BOOST_CHECK(handle.error().toString().find("markonset") != std::string::npos);
    }
}

// A script result of the wrong shape is a failure and is not corrected silently, because an onset
// table shorter than its input would leave the tail unmarked.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_RejectsWrongShapedResults) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("shape", "Onset", R"(
function markonset(phonemes)
    return { true }
end
)"));
    BOOST_REQUIRE(handle);

    auto *spec = handle->contribution("inference", "m")->as<srt::InferenceSpec>();
    OnsetApi::ImportOptions options{};
    OnsetApi::RuntimeOptions runtime{};
    auto executive = spec->createInference(options, runtime);
    BOOST_REQUIRE(executive);

    OnsetApi::StartInput input;
    input.phonemes.push_back({"a", "b", "c"});
    auto result = static_cast<OnsetApi::Executive *>(executive->get())->start(input);
    BOOST_REQUIRE(!result);
    BOOST_CHECK(result.error().toString().find("1 flags for 3 phonemes") != std::string::npos);
    executive->reset();
}

// A script can loop within a single word, so a word boundary is not a reliable cancellation
// point. The interpreter checks for cancellation between instruction batches, which prevents a
// defective package from blocking a host indefinitely. Without this check, the test would hang
// rather than fail.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_StopsARunawayScript) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("runaway", "S2P", R"(
function s2p(pronunciation)
    while true do end
end
)"));
    BOOST_REQUIRE(handle);

    auto *spec = handle->contribution("inference", "m")->as<srt::InferenceSpec>();
    S2pApi::ImportOptions options{};
    S2pApi::RuntimeOptions runtime{};
    auto executive = spec->createInference(options, runtime);
    BOOST_REQUIRE(executive);
    auto *s2p = static_cast<S2pApi::Executive *>(executive->get());

    // Stops the script after it enters the running state and a short delay elapses. test_PipeChain
    // explains why the wait depends on the state rather than on a delay alone.
    std::thread stopper([s2p] {
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(10);
        while (s2p->state() != srt::ITask::Running && std::chrono::steady_clock::now() < deadline) {
            std::this_thread::yield();
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        (void) s2p->stop();
    });

    S2pApi::StartInput input;
    input.pronunciations.push_back("anything");
    auto result = s2p->start(input);
    stopper.join();

    // A stopped conversion is not a failed conversion: the caller receives the completed results,
    // and the state indicates why the results are incomplete.
    BOOST_REQUIRE(result);
    BOOST_CHECK(s2p->state() == srt::ITask::Canceled);
    BOOST_CHECK((*result)->phonemes.empty());
    executive->reset();
}

// A stopped conversion retains its completed results. The first word converts, the second word
// never returns, and the batch contains one entry rather than none or an incorrect entry.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_KeepsWhatItFinished) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("partial", "S2P", R"(
function s2p(pronunciation)
    if pronunciation == "loop" then
        while true do end
    end
    return { pronunciation }
end
)"));
    BOOST_REQUIRE(handle);

    auto *spec = handle->contribution("inference", "m")->as<srt::InferenceSpec>();
    S2pApi::ImportOptions options{};
    S2pApi::RuntimeOptions runtime{};
    auto executive = spec->createInference(options, runtime);
    BOOST_REQUIRE(executive);
    auto *s2p = static_cast<S2pApi::Executive *>(executive->get());

    // Stops the script after it enters the running state and a short delay elapses. test_PipeChain
    // explains why the wait depends on the state rather than on a delay alone.
    std::thread stopper([s2p] {
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(10);
        while (s2p->state() != srt::ITask::Running && std::chrono::steady_clock::now() < deadline) {
            std::this_thread::yield();
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        (void) s2p->stop();
    });

    S2pApi::StartInput input;
    input.pronunciations.push_back("done");
    input.pronunciations.push_back("loop");
    auto result = s2p->start(input);
    stopper.join();

    BOOST_REQUIRE(result);
    BOOST_CHECK(s2p->state() == srt::ITask::Canceled);
    BOOST_REQUIRE_EQUAL((*result)->phonemes.size(), 1u);
    BOOST_CHECK_EQUAL((*result)->phonemes[0].front(), "done");
    executive->reset();
}

// A stop with no conversion running is a no-op. It must not poison the next conversion.
BOOST_AUTO_TEST_CASE(test_LuaInterpreters_AStopWithNothingRunningIsIgnored) {
    srt::SynthUnit unit;
    auto handle = load(unit, writePackage("carry", "S2P", R"(
function s2p(pronunciation)
    return { pronunciation }
end
)"));
    BOOST_REQUIRE(handle);

    auto spec = handle->contribution("inference", "m")->as<srt::InferenceSpec>();
    S2pApi::ImportOptions options{};
    S2pApi::RuntimeOptions runtime{};
    auto executive = spec->createInference(options, runtime);
    BOOST_REQUIRE(executive);
    auto s2p = static_cast<S2pApi::Executive *>(executive->get());

    (void) s2p->stop();

    S2pApi::StartInput input;
    input.pronunciations.push_back("a");
    auto result = s2p->start(input);
    BOOST_REQUIRE(result);
    BOOST_CHECK(s2p->state() == srt::ITask::Succeeded);
    BOOST_REQUIRE_EQUAL((*result)->phonemes.size(), 1u);
    executive->reset();
}

BOOST_AUTO_TEST_SUITE_END()
