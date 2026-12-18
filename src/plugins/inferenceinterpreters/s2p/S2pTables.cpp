#include "S2pTables.h"

#include <fstream>
#include <sstream>
#include <utility>

#include <stdcorelib/path.h>

#include <textutil/Files.h>

namespace fs = std::filesystem;

namespace wolf::s2p {

    namespace {

        srt::Error parseError(const fs::path &path, std::size_t line, const std::string &what) {
            return srt::Error(srt::Error::InvalidFormat, stdc::path::to_utf8(path) + " line " +
                                                             std::to_string(line) + ": " + what);
        }

        // Splits one TSV line into exactly two columns and rejects every other shape.
        srt::Expected<std::pair<std::string_view, std::string_view>>
            twoColumns(const fs::path &path, std::size_t number, std::string_view line) {
            const auto tab = line.find('\t');
            if (tab == std::string_view::npos) {
                return parseError(path, number, "missing tab separator");
            }
            if (line.find('\t', tab + 1) != std::string_view::npos) {
                return parseError(path, number, "multiple tab separators");
            }
            if (tab == 0) {
                return parseError(path, number, "empty first column");
            }
            if (tab + 1 == line.size()) {
                return parseError(path, number, "empty second column");
            }
            return std::make_pair(line.substr(0, tab), line.substr(tab + 1));
        }

    }

    std::vector<std::string> splitPronunciation(std::string_view pronunciation) {
        std::vector<std::string> phonemes;
        std::size_t begin = 0;
        while (begin < pronunciation.size()) {
            const auto end = pronunciation.find(' ', begin);
            const auto piece = pronunciation.substr(
                begin, end == std::string_view::npos ? std::string_view::npos : end - begin);
            if (!piece.empty()) {
                phonemes.emplace_back(piece);
            }
            if (end == std::string_view::npos) {
                break;
            }
            begin = end + 1;
        }
        return phonemes;
    }

    srt::Expected<DictionaryTable> DictionaryTable::load(const fs::path &path) {
        auto text = readWholeFile(path, "S2P dictionary");
        if (!text) {
            return text.takeError();
        }
        std::istringstream stream(*text);

        DictionaryTable table;
        std::string line;
        std::size_t number = 0;
        while (std::getline(stream, line)) {
            ++number;
            stripLineDecorations(line, number == 1);
            if (line.empty()) {
                continue;
            }
            auto columns = twoColumns(path, number, line);
            if (!columns) {
                return columns.takeError();
            }
            auto phonemes = splitPronunciation(columns->second);
            if (phonemes.empty()) {
                return parseError(path, number, "no phonemes");
            }
            if (!table.m_entries.emplace(std::string(columns->first), std::move(phonemes)).second) {
                return parseError(path, number, "duplicate pronunciation");
            }
        }
        return table;
    }

    std::vector<std::string> DictionaryTable::convert(std::string_view pronunciation) const {
        const auto it = m_entries.find(pronunciation);
        return it == m_entries.end() ? std::vector<std::string>() : it->second;
    }

    srt::Expected<MappingTable> MappingTable::load(const fs::path &path) {
        auto text = readWholeFile(path, "S2P mapping");
        if (!text) {
            return text.takeError();
        }
        std::istringstream stream(*text);

        MappingTable table;
        std::string line;
        std::size_t number = 0;
        while (std::getline(stream, line)) {
            ++number;
            stripLineDecorations(line, number == 1);
            if (line.empty()) {
                continue;
            }
            auto columns = twoColumns(path, number, line);
            if (!columns) {
                return columns.takeError();
            }
            // The target column names exactly one phoneme. Space is the reserved delimiter of the
            // pronunciation layer, so a value containing a space is a sequence of phonemes and
            // would reach the caller as one element with its separators intact.
            if (columns->second.find(' ') != std::string_view::npos) {
                return parseError(path, number, "the target column must hold exactly one phoneme");
            }
            if (!table.m_entries.emplace(std::string(columns->first), std::string(columns->second))
                     .second) {
                return parseError(path, number, "duplicate source phoneme");
            }
        }
        return table;
    }

    std::vector<std::string> MappingTable::convert(std::string_view pronunciation) const {
        auto phonemes = splitPronunciation(pronunciation);
        for (auto &phoneme : phonemes) {
            if (const auto it = m_entries.find(phoneme); it != m_entries.end()) {
                phoneme = it->second;
            }
        }
        return phonemes;
    }

}
