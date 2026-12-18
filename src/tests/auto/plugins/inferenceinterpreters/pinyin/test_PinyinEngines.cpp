#include <system_error>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include <pinyin/PinyinEngines.h>

#define BOOST_TEST_MAIN
#include <boost/test/unit_test.hpp>

namespace {

    class FakeEngine final : public wolf::pinyin::Engine {
    public:
        enum class Mode {
            Ok,
            Failing,
            Short,
        };

        Mode mode = Mode::Ok;

        srt::Expected<std::vector<wolf::pinyin::CharacterResult>>
            convert(const std::vector<std::string> &characters) const override {
            if (mode == Mode::Failing) {
                return srt::Error(srt::Error::FeatureNotSupported, "synthetic engine failure");
            }
            if (mode == Mode::Short) {
                return std::vector<wolf::pinyin::CharacterResult>(characters.size() + 1);
            }
            std::vector<wolf::pinyin::CharacterResult> result(characters.size());
            for (std::size_t i = 0; i < characters.size(); ++i) {
                result[i].pronunciation = characters[i];
                result[i].candidates.push_back(characters[i]);
            }
            return result;
        }
    };

    struct TemporaryDirectory {
        std::filesystem::path path =
            std::filesystem::temp_directory_path() /
            ("class-tests-" +
             std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
        TemporaryDirectory() {
            std::filesystem::create_directories(path);
        }
        ~TemporaryDirectory() {
            std::error_code error;
            std::filesystem::remove_all(path, error);
        }
        std::filesystem::path write(const std::string &name, const std::string &text) {
            const auto result = path / name;
            std::ofstream stream(result, std::ios::binary);
            stream << text;
            BOOST_REQUIRE(stream.good());
            return result;
        }
    };

}

BOOST_AUTO_TEST_CASE(convert_batch_passes_through_engine_errors_and_rejects_row_mismatch) {
    FakeEngine engine;
    const std::vector<std::string> characters{"a", "b"};

    auto converted = wolf::pinyin::convertBatch(engine, characters);
    BOOST_REQUIRE(converted);
    BOOST_REQUIRE_EQUAL(converted->size(), 2u);
    BOOST_CHECK_EQUAL((*converted)[0].pronunciation, "a");

    engine.mode = FakeEngine::Mode::Failing;
    auto failed = wolf::pinyin::convertBatch(engine, characters);
    BOOST_REQUIRE(!failed);
    BOOST_CHECK(failed.error().code() == srt::Error::FeatureNotSupported);
    BOOST_CHECK_MESSAGE(failed.error().message().find("synthetic engine failure") !=
                            std::string::npos,
                        failed.error().message());

    engine.mode = FakeEngine::Mode::Short;
    auto shortRows = wolf::pinyin::convertBatch(engine, characters);
    BOOST_REQUIRE(!shortRows);
    BOOST_CHECK(shortRows.error().code() == srt::Error::InvalidFormat);
    BOOST_CHECK_MESSAGE(shortRows.error().message().find("3 readings for 2 characters") !=
                            std::string::npos,
                        shortRows.error().message());
}

BOOST_AUTO_TEST_CASE(registry_rejects_unknown_dialects_and_missing_dictionaries) {
    BOOST_CHECK(wolf::pinyin::PinyinEngineRegistry::isKnownRef("mandarin"));
    BOOST_CHECK(wolf::pinyin::PinyinEngineRegistry::isKnownRef("cantonese"));
    BOOST_CHECK(!wolf::pinyin::PinyinEngineRegistry::isKnownRef("unknown"));
    TemporaryDirectory temporary;
    auto unknown = wolf::pinyin::PinyinEngineRegistry::createEngine(temporary.path, "unknown");
    BOOST_REQUIRE(!unknown);
    BOOST_CHECK(unknown.error().code() == srt::Error::FeatureNotSupported);
    for (const auto &dialect : {"mandarin", "cantonese"}) {
        auto missing = wolf::pinyin::PinyinEngineRegistry::createEngine(temporary.path, dialect);
        BOOST_REQUIRE(!missing);
        BOOST_CHECK(missing.error().code() == srt::Error::FileNotFound);
    }
}
