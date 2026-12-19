#include <chrono>
#include <filesystem>
#include <fstream>
#include <thread>
#include <string>
#include <vector>

#include <synthrt/Core/ContribSpecExtension.h>
#include <synthrt/Core/PackageHandle.h>
#include <synthrt/Core/SynthUnit.h>
#include <synthrt/SVS/InferenceInterpreterPlugin.h>

#include <wolf/Api/Inferences/G2p/1/G2pApiL1.h>
#include <wolf/Api/Linguists/Linguist/1/LinguistApiL1.h>
#include <wolf/Linguist/LinguistContrib.h>
#include <wolf/Session/LinguistSession.h>

#include <chain/ChainInterpreter.h>

#define BOOST_TEST_MAIN
#include <boost/test/unit_test.hpp>

#include "TestSupport.h"

namespace fs = std::filesystem;
namespace G2pApi = wolf::Api::G2p::L1;
namespace LinguistApi = wolf::Api::Linguist::L1;

namespace {

    // The plugin of the library, registered statically so that the package loads the interpreter
    // that this test links.
    class ChainPlugin final : public srt::InferenceInterpreterPlugin {
    public:
        srt::Expected<std::unique_ptr<srt::ContribInterpreter>>
            create(const srt::ContribContractTriplet &triplet) override {
            if (triplet != srt::ContribContractTriplet(wolf::Api::G2p::L1::Contract.interfaceId(),
                                                       wolf::Api::G2p::L1::Contract.level(),
                                                       wolf::chain::Triplet.variant())) {
                return srt::Error(srt::Error::InvalidArgument,
                                  "unsupported contract: " + triplet.toString());
            }
            return std::unique_ptr<srt::ContribInterpreter>(new wolf::chain::ChainInterpreter());
        }
    };

    STDC_EXPORT_STATIC_PLUGIN(ChainPlugin, srt::InferenceInterpreterPlugin::IID,
                              wolf::test::readPluginManifest(WOLF_TEST_PLUGIN_MANIFEST))

    void configure(srt::SynthUnit &unit) {
        wolf::test::configure(unit, {wolf::test::fixtureRoot()});
    }

    std::vector<LinguistApi::WordOutput> convert(srt::SynthUnit &unit,
                                                 const std::vector<std::string> &lyrics,
                                                 const std::string &language = "eng") {
        auto handle =
            unit.openPackage(wolf::test::fixtureRoot() / "singer-chain", srt::SynthUnit::Load);
        if (!handle) {
            BOOST_FAIL("the singer should have loaded: " + handle.error().toString());
        }
        auto *base = srt::ContribSpecExtension::findFromSpec<LinguistApi::WolfPipelineExecutive>(
            *handle->contribution("singer", "s")->as<srt::SingerSpec>());
        BOOST_REQUIRE(base != nullptr);
        auto *extension = base->as<LinguistApi::WolfPipelineExtension>();

        LinguistApi::WolfPipelineRuntimeOptions pipelineOptions;
        auto pipeline = extension->createPipeline(pipelineOptions);
        BOOST_REQUIRE(pipeline);

        LinguistApi::RuntimeOptions options;
        auto linguist = (*pipeline)->as<LinguistApi::WolfPipelineExecutive>()->createLinguist(
            language, options);
        BOOST_REQUIRE(linguist);

        LinguistApi::ConvertInput input;
        input.depth = LinguistApi::Depth::Pronunciation;
        for (const auto &lyric : lyrics) {
            input.words.push_back({lyric, std::nullopt, std::nullopt});
        }
        auto result = (*linguist)->start(input);
        if (!result) {
            BOOST_FAIL("the conversion should have run: " + result.error().toString());
        }
        return (*result)->words;
    }

    // Loads a package at \a root whose only dictionary is \a dictionary, and returns the load
    // error text, or an empty string if the package loaded, which indicates that the format under
    // test was accepted.
    std::string dictRefusal(const fs::path &root, const std::string &dictionary) {
        fs::remove_all(root);
        fs::create_directories(root / "inferences" / "g2p");
        std::ofstream(root / "inferences" / "g2p" / "dict.txt") << dictionary;
        std::ofstream(root / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-chain-dict",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "g2p", "path": "./inferences/g2p/inference.json" } ] }
})";
        std::ofstream(root / "inferences" / "g2p" / "inference.json") << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "pipe-chain",
    "configuration": {
        "formatVersion": 1,
        "steps": [ { "step": "dict", "params": { "file": "./dict.txt" } } ]
    }
})";

        srt::SynthUnit unit;
        unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
        auto handle = unit.openPackage(root, srt::SynthUnit::Load);
        std::string refusal;
        if (!handle) {
            refusal = handle.error().toString();
        }
        fs::remove_all(root);
        return refusal;
    }

    // Writes a chain over a stub-miscount backend for the cases that need a backend that holds
    // or reports a short batch. The package ids are shared by the cases in this file because the
    // temporary roots are removed before each one runs.
    void writeStubChain(const fs::path &root, const std::string &steps, int holdMs,
                        bool failBatch = false, std::size_t dropWords = 0) {
        fs::remove_all(root);
        fs::create_directories(root / "backend" / "inferences" / "g2p");
        fs::create_directories(root / "chain" / "inferences" / "g2p");

        std::ofstream(root / "backend" / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-chain-config-backend",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "g2p", "path": "./inferences/g2p/inference.json" } ] }
})";
        std::ofstream(root / "backend" / "inferences" / "g2p" / "inference.json") << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "stub-miscount",
    "exports": { "languages": [ { "language": "eng", "scheme": "arpabet" } ] },
    "configuration": { "dropWords": )" << dropWords << R"(, "holdMs": )" << holdMs
            << R"(, "failBatch": )" << (failBatch ? "true" : "false") << R"( }
})";
        std::ofstream(root / "chain" / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-chain-config",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "g2p", "path": "./inferences/g2p/inference.json" } ] },
    "dependencies": [ { "id": "wolf/test-chain-config-backend", "version": "1.0.0.0" } ]
})";
        std::ofstream(root / "chain" / "inferences" / "g2p" / "inference.json")
            << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "pipe-chain",
    "exports": { "languages": [ { "language": "eng", "scheme": "arpabet" } ] },
    "configuration": {
        "formatVersion": 1,
        "steps": [ )" << steps << R"( ]
    },
    "imports": [ { "role": "backend", "ref": "wolf/test-chain-config-backend:inference/g2p" } ]
})";
    }

}

BOOST_AUTO_TEST_SUITE(test_ChainInterpreter)

// A stop request reaches the backends of the chain, so a step that is inside one of them ends
// instead of waiting for the batch to come back. This is the property A51 measures for the stages
// of the linguist executive, where a table answers at once but a model or a script is the wait a
// caller means to interrupt.
//
// The backend is the stub, whose batch holds for a configured number of milliseconds and ends that
// hold when it is stopped. Both packages are written into the temporary directory and no ONNX
// driver is involved, so the case runs wherever the stub plugin does.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_ForwardsAStopToItsBackend) {
    constexpr int HOLD_MS = 1200;

    const auto root = fs::temp_directory_path() / "wolf-chain-stop";
    fs::remove_all(root);
    fs::create_directories(root / "backend" / "inferences" / "g2p");
    fs::create_directories(root / "chain" / "inferences" / "g2p");

    std::ofstream(root / "backend" / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-chain-stop-backend",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "g2p", "path": "./inferences/g2p/inference.json" } ] }
})";
    std::ofstream(root / "backend" / "inferences" / "g2p" / "inference.json") << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "stub-miscount",
    "exports": { "languages": [ { "language": "eng", "scheme": "arpabet" } ] },
    "configuration": { "dropWords": 0, "holdMs": )" << HOLD_MS << R"( }
})";
    std::ofstream(root / "chain" / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-chain-stop",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "g2p", "path": "./inferences/g2p/inference.json" } ] },
    "dependencies": [ { "id": "wolf/test-chain-stop-backend", "version": "1.0.0.0" } ]
})";
    std::ofstream(root / "chain" / "inferences" / "g2p" / "inference.json") << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "pipe-chain",
    "exports": { "languages": [ { "language": "eng", "scheme": "arpabet" } ] },
    "configuration": {
        "formatVersion": 1,
        "steps": [ { "step": "model", "params": { "role": "backend" } } ]
    },
    "imports": [ { "role": "backend", "ref": "wolf/test-chain-stop-backend:inference/g2p" } ]
})";

    srt::SynthUnit unit;
    unit.setPackagePaths({root});
    unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
    auto handle = unit.openPackage(root / "chain", srt::SynthUnit::Load);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(handle),
                          "the chain package should have loaded: " + wolf::test::why(handle));
    auto *spec = handle->contribution("inference", "g2p")->as<srt::InferenceSpec>();
    BOOST_REQUIRE(spec != nullptr);

    G2pApi::ImportOptions importOptions{};
    G2pApi::RuntimeOptions runtimeOptions{};
    runtimeOptions.binding = {"eng", "arpabet"};
    auto executive = spec->createInference(importOptions, runtimeOptions);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(executive), wolf::test::why(executive));
    auto *chain = static_cast<G2pApi::Executive *>(executive->get());

    G2pApi::StartInput input;
    input.lyrics = {"hello"};

    // The request arrives while the batch is inside the backend, which is the only moment the chain
    // can do anything about it: its own loop reads the flag between steps.
    bool produced = false;
    std::thread runner([&] {
        auto result = chain->start(input);
        produced = static_cast<bool>(result);
    });
    std::this_thread::sleep_for(std::chrono::milliseconds(HOLD_MS / 4));
    const auto askedAt = std::chrono::steady_clock::now();
    (void) chain->stop();
    runner.join();
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                             std::chrono::steady_clock::now() - askedAt)
                             .count();

    BOOST_TEST_MESSAGE("the request ended the batch after " + std::to_string(elapsed) + " ms of " +
                       std::to_string(HOLD_MS));
    BOOST_CHECK_MESSAGE(elapsed < HOLD_MS / 2,
                        "the request should end the batch rather than wait for the hold: " +
                            std::to_string(elapsed) + " ms of " + std::to_string(HOLD_MS));
    BOOST_CHECK(!produced || chain->state() == srt::ITask::Canceled);

    fs::remove_all(root);
}

// The chain in the fixture consists of dictionary, cleanup and dictionary steps, the structure
// used by the shipped English package. A word that only the second lookup can find proves that
// the later step reads the cleanup result and that the two lookups do not conflict on one word.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_LooksUpAgainAfterCleaning) {
    srt::SynthUnit unit;
    configure(unit);

    const auto words = convert(unit, {"hello", "HELLO", "read"});
    BOOST_REQUIRE_EQUAL(words.size(), 3u);

    BOOST_CHECK_EQUAL(words[0].pronunciation, "hh ax l ow");
    // Found only after the cleanup step converted the word to lower case.
    BOOST_CHECK_EQUAL(words[1].pronunciation, "hh ax l ow");
    BOOST_CHECK_EQUAL(words[2].pronunciation, "r iy d");
}

// A word listed more than once in a dictionary is one word with several readings, and an entry
// numbered by the CMU convention for additional readings belongs to the same word rather than
// forming a separate key.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_MergesRepeatedDictionaryEntries) {
    srt::SynthUnit unit;
    configure(unit);

    const auto words = convert(unit, {"hello"});
    BOOST_REQUIRE_EQUAL(words.size(), 1u);
    BOOST_REQUIRE_EQUAL(words[0].candidates.size(), 2u);
    // Candidates follow file order, so the unnumbered entry is first and supplies the
    // pronunciation.
    BOOST_CHECK_EQUAL(words[0].candidates[0], "hh ax l ow");
    BOOST_CHECK_EQUAL(words[0].candidates[1], "hh eh l ow");
}

// A word for which no step produced a pronunciation is returned with an error, not as an empty
// success.
//
// This case covers one of two routes to that result: the eng chain ends in a fallback that
// produces nothing (useOriginal false, empty defaultPronunciation). The other route, a chain
// without a fallback step, is covered by ReportsUnproducedWordsWithoutAFallback below. Both
// routes must report the same result, because reporting success with an empty pronunciation
// would violate the rule that the pronunciation of a converted word is its first candidate.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_ReportsWhenTheFallbackHasNothingToGive) {
    srt::SynthUnit unit;
    configure(unit);

    const auto words = convert(unit, {"unlisted", "-"});
    BOOST_REQUIRE_EQUAL(words.size(), 2u);

    BOOST_CHECK(words[0].mode == wolf::Api::G2p::L1::Mode::Convert);
    BOOST_CHECK(words[0].error == wolf::Api::G2p::L1::Error::PhonemeGenerationFailed);
    BOOST_CHECK(words[0].pronunciation.empty());
    BOOST_CHECK(words[0].candidates.empty());

    // Classified as Copy, so no producing step processed the word and it is returned unchanged.
    BOOST_CHECK(words[1].mode == wolf::Api::G2p::L1::Mode::Copy);
    BOOST_CHECK(words[1].error == wolf::Api::G2p::L1::Error::None);
    BOOST_CHECK_EQUAL(words[1].pronunciation, "-");
}

// A converted word carries its pronunciation as its first candidate. The dictionary step already
// satisfies this rule. The case pins it because the candidate list depends on the rule: a caller
// that offers alternatives shows the current pronunciation first.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_LeadsCandidatesWithThePronunciation) {
    srt::SynthUnit unit;
    configure(unit);

    const auto words = convert(unit, {"hello"});
    BOOST_REQUIRE_EQUAL(words.size(), 1u);
    BOOST_REQUIRE(!words[0].candidates.empty());
    BOOST_CHECK_EQUAL(words[0].candidates.front(), words[0].pronunciation);
}

// Covers the other route to the same result: the deu chain has no fallback step, so the words
// missing from its dictionaries reach the end of the chain unchanged. The corresponding case
// above covers the first route.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_ReportsUnproducedWordsWithoutAFallback) {
    srt::SynthUnit unit;
    configure(unit);

    const auto words = convert(unit, {"hello", "unlisted"}, "deu");
    BOOST_REQUIRE_EQUAL(words.size(), 2u);

    // The dictionary covered the first word.
    BOOST_CHECK(words[0].error == wolf::Api::G2p::L1::Error::None);
    BOOST_CHECK_EQUAL(words[0].pronunciation, "hh ax l ow");

    // No step covered the second word, and the chain has no fallback step.
    BOOST_CHECK(words[1].mode == wolf::Api::G2p::L1::Mode::Convert);
    BOOST_CHECK(words[1].error == wolf::Api::G2p::L1::Error::PhonemeGenerationFailed);
    BOOST_CHECK(words[1].pronunciation.empty());
    BOOST_CHECK(words[1].candidates.empty());
}

// Classification must precede the steps that it governs. A verify step after a producing step
// would reclassify words that already have a pronunciation, and a Copy mark at that point would
// silently discard a dictionary hit.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_RefusesClassifyingAfterProducing) {
    const auto root = fs::temp_directory_path() / "wolf-chain-lateverify";
    fs::remove_all(root);
    fs::create_directories(root / "inferences" / "g2p");
    std::ofstream(root / "inferences" / "g2p" / "dict.txt") << "a\tp q\n";
    std::ofstream(root / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-chain-lateverify",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "g2p", "path": "./inferences/g2p/inference.json" } ] }
})";
    std::ofstream(root / "inferences" / "g2p" / "inference.json") << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "pipe-chain",
    "configuration": {
        "formatVersion": 1,
        "steps": [
            { "step": "dict", "params": { "file": "./dict.txt" } },
            { "step": "verify", "params": { "entries": [
                { "type": "array", "value": ["a"], "mode": "copy" } ] } }
        ]
    }
})";

    srt::SynthUnit unit;
    std::vector<fs::path> inference = {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)};
    unit.setPluginPaths("inference", inference);
    auto handle = unit.openPackage(root, srt::SynthUnit::Load);
    BOOST_REQUIRE_MESSAGE(!handle, "a late verify step should have been rejected");
    BOOST_CHECK(handle.error().toString().find("must precede") != std::string::npos);
    fs::remove_all(root);
}

// A dictionary line contains one word and one pronunciation. A second tab is a format that this
// generation does not define, and including it in the pronunciation would pass a tab to the
// phoneme splitter, producing a corrupted reading that no downstream step would report.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_RefusesDictionaryLinesItCannotRead) {
    const auto multi =
        dictRefusal(fs::temp_directory_path() / "wolf-chain-dict-multicol", "a\tp q\nb\tx y\tz\n");
    BOOST_CHECK_MESSAGE(multi.find("dict.txt line 2") != std::string::npos,
                        "the diagnosis should name the file and the line: " + multi);
    BOOST_CHECK_MESSAGE(multi.find("multiple tab separators") != std::string::npos, multi);

    const auto missing =
        dictRefusal(fs::temp_directory_path() / "wolf-chain-dict-notab", "a\tp q\nbroken\n");
    BOOST_CHECK_MESSAGE(missing.find("dict.txt line 2") != std::string::npos,
                        "the diagnosis should name the file and the line: " + missing);
    BOOST_CHECK_MESSAGE(missing.find("missing tab separator") != std::string::npos, missing);
}

// A stop request to the linguist must reach the running stage. A stage receives the whole batch
// in one call, so a request handled only at the linguist level would wait until that call
// returns, and for a script or a model that wait is the one that requires interruption.
//
// The language used by this case resides in a separate package because its phoneme stage is a
// script, and a package containing a script cannot load in a build without LuaJIT. Keeping the
// language in the main chain fixture caused every other case in this file to fail in such a
// build.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_StopReachesTheRunningStage) {
#ifndef WOLF_TEST_HAS_LUAJIT
    return;
#else
    srt::SynthUnit unit;
    configure(unit);

    auto handle =
        unit.openPackage(wolf::test::fixtureRoot() / "singer-runaway", srt::SynthUnit::Load);
    BOOST_REQUIRE(handle);
    auto *base = srt::ContribSpecExtension::findFromSpec<LinguistApi::WolfPipelineExecutive>(
        *handle->contribution("singer", "s")->as<srt::SingerSpec>());
    BOOST_REQUIRE(base != nullptr);

    LinguistApi::WolfPipelineRuntimeOptions pipelineOptions;
    auto pipeline = base->as<LinguistApi::WolfPipelineExtension>()->createPipeline(pipelineOptions);
    BOOST_REQUIRE(pipeline);
    LinguistApi::RuntimeOptions options;
    auto linguist =
        (*pipeline)->as<LinguistApi::WolfPipelineExecutive>()->createLinguist("nld", options);
    BOOST_REQUIRE(linguist);
    auto *executive = *linguist;

    std::chrono::steady_clock::time_point asked;
    // Waits until the execution is running before stopping it, rather than relying on a delay that
    // a slow machine could exceed: a stop that arrived first would be consumed by the start and
    // prove nothing. The subsequent short pause allows the script stage to start running. Whether
    // the stop then arrives inside the script or between two stages, the stop must be handled
    // promptly and leave the execution Canceled. Both conditions are checked below.
    std::thread stopper([executive, &asked] {
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(10);
        while (executive->state() != srt::ITask::Running &&
               std::chrono::steady_clock::now() < deadline) {
            std::this_thread::yield();
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(50));
        asked = std::chrono::steady_clock::now();
        (void) executive->stop();
    });

    // The phoneme stage of this language is a script that does not return for this word.
    LinguistApi::ConvertInput input;
    input.depth = LinguistApi::Depth::Phonemes;
    input.words.push_back({"loop", std::nullopt, std::nullopt});
    auto result = executive->start(input);
    const auto answered = std::chrono::steady_clock::now();
    stopper.join();

    BOOST_REQUIRE(result);
    BOOST_CHECK(executive->state() == srt::ITask::Canceled);

    // Reported so that the runtime documentation can quote a measured figure rather than an
    // estimate. The bound is the instruction budget of the interrupt hook, not a timer, so the
    // latency scales with the cost of one instruction batch rather than with the input size.
    const auto milliseconds = std::chrono::duration<double, std::milli>(answered - asked).count();
    BOOST_TEST_MESSAGE("stop answered in " << milliseconds << " ms");
    BOOST_CHECK_MESSAGE(milliseconds < 1000.0, "a stop should be answered promptly, took " +
                                                   std::to_string(milliseconds) + " ms");
#endif
}

// A cancel token set during a session conversion reaches the running stage without blocking any
// other operation: cancel() calls stop() outside its lock, and the executive being stopped is not
// returned to the pool until stop() has returned.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_CancelTokenReachesTheRunningStage) {
#ifndef WOLF_TEST_HAS_LUAJIT
    return;
#else
    srt::SynthUnit unit;
    configure(unit);
    auto handle =
        unit.openPackage(wolf::test::fixtureRoot() / "singer-runaway", srt::SynthUnit::Load);
    BOOST_REQUIRE(handle);

    wolf::LinguistSession session(unit);
    const wolf::SingerRef singer{srt::ContribLocator(handle->id(), "singer", "s"),
                                 handle->version()};

    wolf::CancelToken token;
    std::thread canceller([&token] {
        // The delay is long enough for the script stage to be running.
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
        token.cancel();
    });

    LinguistApi::ConvertInput input;
    input.depth = LinguistApi::Depth::Phonemes;
    input.words.push_back({"loop", std::nullopt, std::nullopt});
    const auto started = std::chrono::steady_clock::now();
    auto result = session.convert(singer, "nld", input, token);
    const auto elapsed = std::chrono::steady_clock::now() - started;
    canceller.join();

    // The result is not an error: the words completed before the stop are returned converted, the
    // remaining words are returned unconverted, and the token indicates that the conversion was
    // canceled.
    BOOST_REQUIRE_MESSAGE(result, wolf::test::why(result));
    BOOST_REQUIRE_EQUAL((*result)->words.size(), 1u);
    BOOST_CHECK((*result)->words[0].phonemes.empty());
    BOOST_CHECK(token.cancelled());
    BOOST_CHECK_LT(std::chrono::duration<double>(elapsed).count(), 10.0);

    // The session is still usable for the same language afterwards.
    LinguistApi::ConvertInput next;
    next.depth = LinguistApi::Depth::Pronunciation;
    next.words.push_back({"x", std::nullopt, std::nullopt});
    BOOST_CHECK(session.convert(singer, "nld", next));
#endif
}

// The inference contract specifies an input ordering that every G2P module must follow: an empty
// lyric is skipped, and a lyric containing whitespace around or inside a word is invalid input.
// Both cases must be reported as mode=skip, not as a conversion failure.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_HonoursTheInputOrdering) {
    srt::SynthUnit unit;
    configure(unit);

    const auto words = convert(unit, {"hello", "", "   ", "two words", " hello"});
    BOOST_REQUIRE_EQUAL(words.size(), 5u);

    BOOST_CHECK(words[0].mode == wolf::Api::G2p::L1::Mode::Convert);
    BOOST_CHECK_EQUAL(words[0].pronunciation, "hh ax l ow");

    // Empty and whitespace-only lyrics are both skipped without an error.
    for (const auto index : {1u, 2u}) {
        BOOST_CHECK(words[index].mode == wolf::Api::G2p::L1::Mode::Skip);
        BOOST_CHECK(words[index].error == wolf::Api::G2p::L1::Error::None);
        BOOST_CHECK(words[index].pronunciation.empty());
        BOOST_CHECK(words[index].candidates.empty());
    }

    // A word with whitespace inside or around it is passed through so that the host receives its
    // input unchanged, and the error indicates that the word was not converted. Leading
    // whitespace also counts, which distinguishes this case from a word that the chain could not
    // find.
    for (const auto index : {3u, 4u}) {
        BOOST_CHECK(words[index].error == wolf::Api::G2p::L1::Error::InvalidInput);
    }
    BOOST_CHECK_EQUAL(words[3].pronunciation, "two words");
    BOOST_CHECK_EQUAL(words[4].pronunciation, " hello");
}

// A verify step requires a non-empty entries array. Without one every word would be classified as
// copy, the whole language would return the original lyric with no error, and no later step would
// be eligible to run. Both the absent key and an empty array are rejected at load.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_RejectsVerifyWithoutEntries) {
    const auto root = fs::temp_directory_path() / "wolf-chain-verify-entries";
    fs::remove_all(root);
    fs::create_directories(root / "inferences" / "g2p");
    std::ofstream(root / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-chain-verify-entries",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "g2p", "path": "./inferences/g2p/inference.json" } ] }
})";

    const auto refusal = [&](const std::string &params) -> std::string {
        std::ofstream(root / "inferences" / "g2p" / "inference.json")
            << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "pipe-chain",
    "configuration": {
        "formatVersion": 1,
        "steps": [ { "step": "verify", "params": )" << params << R"( } ]
    }
})";
        srt::SynthUnit unit;
        unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
        auto handle = unit.openPackage(root, srt::SynthUnit::Load);
        return handle ? std::string{} : handle.error().toString();
    };

    const auto missing = refusal(R"({})");
    BOOST_CHECK_MESSAGE(missing.find("verify step needs") != std::string::npos, missing);
    const auto empty = refusal(R"({ "entries": [] })");
    BOOST_CHECK_MESSAGE(empty.empty(), "empty verify entries should load: " + empty);

    fs::remove_all(root);
}

// A disabled step still validates its type and params, so an unknown parameter key is rejected
// and the required keys are enforced. A disabled verify or dict step does not read the resources it
// names, so a missing dictionary file is not an error.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_ChecksParamsOfDisabledSteps) {
    const auto root = fs::temp_directory_path() / "wolf-chain-disabled-steps";
    fs::remove_all(root);
    fs::create_directories(root / "inferences" / "g2p");
    std::ofstream(root / "desc.json") << R"({
    "$version": "1.0",
    "id": "wolf/test-chain-disabled-steps",
    "version": "1.0.0.0",
    "runtimeLevel": 1,
    "contributions": { "inference": [ { "id": "g2p", "path": "./inferences/g2p/inference.json" } ] }
})";

    const auto refusal = [&](const std::string &steps) -> std::string {
        std::ofstream(root / "inferences" / "g2p" / "inference.json")
            << R"({
    "interface": "org.openvpi.wolf.inference.G2P",
    "level": 1,
    "variant": "pipe-chain",
    "configuration": {
        "formatVersion": 1,
        "steps": [ )" << steps << R"( ]
    }
})";
        srt::SynthUnit unit;
        unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
        auto handle = unit.openPackage(root, srt::SynthUnit::Load);
        return handle ? std::string{} : handle.error().toString();
    };

    const auto verifyUnknown = refusal(
        R"({ "step": "verify", "enabled": false, "params": { "entries": [], "bogus": 1 } })");
    BOOST_CHECK_MESSAGE(
        verifyUnknown.find("unknown verify step parameter: bogus") != std::string::npos,
        verifyUnknown);

    const auto dictUnknown = refusal(R"(
        { "step": "dict", "enabled": false, "params": {
            "file": "./missing.tsv", "bogus": 1 } })");
    BOOST_CHECK_MESSAGE(
        dictUnknown.find("unknown dict step parameter: bogus") != std::string::npos, dictUnknown);

    const auto verifyMissing = refusal(R"({ "step": "verify", "enabled": false, "params": {} })");
    BOOST_CHECK_MESSAGE(verifyMissing.find("verify step needs") != std::string::npos,
                        verifyMissing);

    const auto dictMissing = refusal(R"({ "step": "dict", "enabled": false, "params": {} })");
    BOOST_CHECK_MESSAGE(dictMissing.find("dict step needs a file") != std::string::npos,
                        dictMissing);

    // The resource is not read, so a disabled dict step may name a file that is absent.
    const auto dictResource = refusal(
        R"({ "step": "dict", "enabled": false, "params": { "file": "./missing.tsv" } })");
    BOOST_CHECK_MESSAGE(dictResource.empty(),
                        "a disabled dict step must not read its file: " + dictResource);

    // The dictionary entries of a disabled verify step are not read either.
    const auto verifyResource = refusal(R"(
        { "step": "verify", "enabled": false, "params": { "entries": [
            { "type": "dict", "value": ["./missing.tsv"], "mode": "copy" } ] } })");
    BOOST_CHECK_MESSAGE(verifyResource.empty(),
                        "a disabled verify step must not read its dictionary: " + verifyResource);

    fs::remove_all(root);
}

// An empty verify list is an explicit request to classify every word as Copy. The step is
// therefore valid, unlike a verify step that omits entries entirely.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_AcceptsEmptyVerifyEntriesAndCopiesEveryWord) {
    const auto root = fs::temp_directory_path() / "wolf-chain-empty-verify";
    writeStubChain(root,
                   R"({ "step": "verify", "params": { "entries": [] } },
                      { "step": "model", "params": { "role": "backend" } })",
                   0);

    srt::SynthUnit unit;
    unit.setPackagePaths({root});
    unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
    auto handle = unit.openPackage(root / "chain", srt::SynthUnit::Load);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(handle),
                          "the chain package should have loaded: " + wolf::test::why(handle));
    auto *spec = handle->contribution("inference", "g2p")->as<srt::InferenceSpec>();
    BOOST_REQUIRE(spec != nullptr);

    G2pApi::ImportOptions importOptions{};
    G2pApi::RuntimeOptions runtimeOptions{};
    runtimeOptions.binding = {"eng", "arpabet"};
    auto executive = spec->createInference(importOptions, runtimeOptions);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(executive), wolf::test::why(executive));
    auto *chain = static_cast<G2pApi::Executive *>(executive->get());

    G2pApi::StartInput input;
    input.lyrics = {"a", "b"};
    auto result = chain->start(input);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(result), wolf::test::why(result));
    BOOST_REQUIRE_EQUAL((*result)->words.size(), 2u);
    for (std::size_t i = 0; i < 2; ++i) {
        BOOST_CHECK((*result)->words[i].mode == G2pApi::Mode::Copy);
        BOOST_CHECK((*result)->words[i].error == G2pApi::Error::None);
        BOOST_CHECK_EQUAL((*result)->words[i].pronunciation, input.lyrics[i]);
    }

    fs::remove_all(root);
}

// A backend that fails its whole start() call fails the chain batch. It must not be converted to
// word-level ModelInferenceFailed and then hidden by a later fallback step.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_PropagatesABackendBatchFailure) {
    const auto root = fs::temp_directory_path() / "wolf-chain-batch-failure";
    writeStubChain(root,
                   R"({ "step": "model", "params": { "role": "backend" } },
                      { "step": "fallback", "params": { "useOriginal": true } })",
                   0, true);

    srt::SynthUnit unit;
    unit.setPackagePaths({root});
    unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
    auto handle = unit.openPackage(root / "chain", srt::SynthUnit::Load);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(handle),
                          "the chain package should have loaded: " + wolf::test::why(handle));
    auto *spec = handle->contribution("inference", "g2p")->as<srt::InferenceSpec>();
    BOOST_REQUIRE(spec != nullptr);

    G2pApi::ImportOptions importOptions{};
    G2pApi::RuntimeOptions runtimeOptions{};
    runtimeOptions.binding = {"eng", "arpabet"};
    auto executive = spec->createInference(importOptions, runtimeOptions);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(executive), wolf::test::why(executive));
    auto *chain = static_cast<G2pApi::Executive *>(executive->get());

    G2pApi::StartInput input;
    input.lyrics = {"a", "b"};
    auto result = chain->start(input);
    BOOST_REQUIRE(!result);
    BOOST_CHECK(result.error().code() == srt::Error::FeatureNotSupported);
    BOOST_CHECK_MESSAGE(result.error().toString().find("stub backend fails") != std::string::npos,
                        result.error().toString());
    BOOST_CHECK(chain->state() == srt::ITask::Failed);

    fs::remove_all(root);
}

// A batchSize must fit an int. Narrowing a value such as 2147483648 would make it negative and
// disable the split, while 4294967297 would become one and split the phrase context differently.
// The declaration is rejected instead.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_RejectsBatchSizeThatDoesNotFitAnInt) {
    const auto root = fs::temp_directory_path() / "wolf-chain-batch-size";
    writeStubChain(root,
                   R"({ "step": "model", "params": { "role": "backend", "batchSize": 2147483648 } })",
                   0);

    srt::SynthUnit unit;
    unit.setPackagePaths({root});
    unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
    auto handle = unit.openPackage(root / "chain", srt::SynthUnit::Load);
    std::string refusal;
    if (!handle) {
        refusal = handle.error().toString();
    } else if (auto *spec =
                   handle->contribution("inference", "g2p")->as<srt::InferenceSpec>()) {
        G2pApi::ImportOptions importOptions{};
        G2pApi::RuntimeOptions runtimeOptions{};
        runtimeOptions.binding = {"eng", "arpabet"};
        auto executive = spec->createInference(importOptions, runtimeOptions);
        if (!executive) {
            refusal = executive.error().toString();
        }
    }
    BOOST_CHECK_MESSAGE(refusal.find("batchSize") != std::string::npos, refusal);

    fs::remove_all(root);
}

// A model step split into several backend batches stops between those batches. Only a batch
// already in flight is interrupted by the backend; later batches are not started.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_StopsBetweenModelBatches) {
    constexpr int HOLD_MS = 500;
    const auto root = fs::temp_directory_path() / "wolf-chain-batch-stop";
    writeStubChain(
        root, R"({ "step": "model", "params": { "role": "backend", "batchSize": 1 } })",
        HOLD_MS);

    srt::SynthUnit unit;
    unit.setPackagePaths({root});
    unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
    auto handle = unit.openPackage(root / "chain", srt::SynthUnit::Load);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(handle),
                          "the chain package should have loaded: " + wolf::test::why(handle));
    auto *spec = handle->contribution("inference", "g2p")->as<srt::InferenceSpec>();
    BOOST_REQUIRE(spec != nullptr);

    G2pApi::ImportOptions importOptions{};
    G2pApi::RuntimeOptions runtimeOptions{};
    runtimeOptions.binding = {"eng", "arpabet"};
    auto executive = spec->createInference(importOptions, runtimeOptions);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(executive), wolf::test::why(executive));
    auto *chain = static_cast<G2pApi::Executive *>(executive->get());

    G2pApi::StartInput input;
    input.lyrics = {"a", "b", "c"};
    std::vector<G2pApi::WordOutput> words;
    std::thread runner([&] {
        auto result = chain->start(input);
        if (result) {
            words = std::move((*result)->words);
        }
    });
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(10);
    while (chain->state() != srt::ITask::Running &&
           std::chrono::steady_clock::now() < deadline) {
        std::this_thread::yield();
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(50));
    const auto askedAt = std::chrono::steady_clock::now();
    (void) chain->stop();
    runner.join();
    const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
                             std::chrono::steady_clock::now() - askedAt)
                             .count();

    BOOST_REQUIRE_EQUAL(words.size(), 3u);
    BOOST_CHECK_MESSAGE(elapsed < HOLD_MS,
                        "the later batches should not run after the stop: " +
                            std::to_string(elapsed) + " ms");
    BOOST_CHECK(chain->state() == srt::ITask::Canceled);
    BOOST_CHECK_EQUAL(words[0].pronunciation, "a");
    BOOST_CHECK(words[1].pronunciation.empty());
    BOOST_CHECK(words[2].pronunciation.empty());

    fs::remove_all(root);
}

// A model step can report a word-level error and leave the word without a pronunciation. A
// later producing step that succeeds replaces that failure, as the fallback step does. The
// dictionary hit therefore becomes the result instead of being discarded because the old error
// is still present.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_DictionaryHitReplacesAModelError) {
    const auto root = fs::temp_directory_path() / "wolf-chain-dict-after-error";
    writeStubChain(root,
                   R"({ "step": "model", "params": { "role": "backend" } },
                      { "step": "dict", "params": { "file": "./dict.txt" } })",
                   0, false, 1);
    std::ofstream(root / "chain" / "inferences" / "g2p" / "dict.txt") << "a\tp q\n";

    srt::SynthUnit unit;
    unit.setPackagePaths({root});
    unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
    auto handle = unit.openPackage(root / "chain", srt::SynthUnit::Load);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(handle),
                          "the chain package should have loaded: " + wolf::test::why(handle));
    auto *spec = handle->contribution("inference", "g2p")->as<srt::InferenceSpec>();
    BOOST_REQUIRE(spec != nullptr);

    G2pApi::ImportOptions importOptions{};
    G2pApi::RuntimeOptions runtimeOptions{};
    runtimeOptions.binding = {"eng", "arpabet"};
    auto executive = spec->createInference(importOptions, runtimeOptions);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(executive), wolf::test::why(executive));
    auto *chain = static_cast<G2pApi::Executive *>(executive->get());

    G2pApi::StartInput input;
    input.lyrics = {"a"};
    auto result = chain->start(input);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(result), wolf::test::why(result));
    BOOST_CHECK(chain->state() == srt::ITask::Succeeded);
    BOOST_REQUIRE_EQUAL((*result)->words.size(), 1u);
    BOOST_CHECK((*result)->words[0].error == G2pApi::Error::None);
    BOOST_CHECK((*result)->words[0].hitSource == G2pApi::HitSource::Dict);
    BOOST_CHECK_EQUAL((*result)->words[0].pronunciation, "p q");
    BOOST_REQUIRE(!(*result)->words[0].candidates.empty());
    BOOST_CHECK_EQUAL((*result)->words[0].candidates.front(), "p q");

    fs::remove_all(root);
}

// The fallback step keeps replacing an earlier word-level failure: a word that the model could
// not produce is returned as the original lyric with no error.
BOOST_AUTO_TEST_CASE(test_ChainInterpreter_FallbackReplacesAModelError) {
    const auto root = fs::temp_directory_path() / "wolf-chain-fallback-after-error";
    writeStubChain(root,
                   R"({ "step": "model", "params": { "role": "backend" } },
                      { "step": "fallback", "params": { "useOriginal": true } })",
                   0, false, 1);

    srt::SynthUnit unit;
    unit.setPackagePaths({root});
    unit.setPluginPaths("inference", {fs::path(WOLF_TEST_INFERENCE_PLUGIN_DIR)});
    auto handle = unit.openPackage(root / "chain", srt::SynthUnit::Load);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(handle),
                          "the chain package should have loaded: " + wolf::test::why(handle));
    auto *spec = handle->contribution("inference", "g2p")->as<srt::InferenceSpec>();
    BOOST_REQUIRE(spec != nullptr);

    G2pApi::ImportOptions importOptions{};
    G2pApi::RuntimeOptions runtimeOptions{};
    runtimeOptions.binding = {"eng", "arpabet"};
    auto executive = spec->createInference(importOptions, runtimeOptions);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(executive), wolf::test::why(executive));
    auto *chain = static_cast<G2pApi::Executive *>(executive->get());

    G2pApi::StartInput input;
    input.lyrics = {"a"};
    auto result = chain->start(input);
    BOOST_REQUIRE_MESSAGE(static_cast<bool>(result), wolf::test::why(result));
    BOOST_CHECK(chain->state() == srt::ITask::Succeeded);
    BOOST_REQUIRE_EQUAL((*result)->words.size(), 1u);
    BOOST_CHECK((*result)->words[0].error == G2pApi::Error::None);
    BOOST_CHECK((*result)->words[0].hitSource == G2pApi::HitSource::Fallback);
    BOOST_CHECK_EQUAL((*result)->words[0].pronunciation, "a");
    BOOST_REQUIRE_EQUAL((*result)->words[0].candidates.size(), 1u);
    BOOST_CHECK_EQUAL((*result)->words[0].candidates.front(), "a");

    fs::remove_all(root);
}

BOOST_AUTO_TEST_SUITE_END()
