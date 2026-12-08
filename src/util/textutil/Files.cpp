#include "Files.h"

#include <cstdint>
#include <sstream>
#include <string>

#include <stdcorelib/path.h>

namespace fs = std::filesystem;

namespace wolf {

    srt::Error::ErrorCode fileErrorCode(const fs::path &path) {
        std::error_code status;
        const bool exists = fs::exists(path, status);
        // A path whose existence cannot be determined is not a missing path. Reporting it as one
        // would present a host fault, such as a share that went away, as an incomplete package.
        if (status) {
            return srt::Error::FileNotOpen;
        }
        return exists ? srt::Error::FileNotOpen : srt::Error::FileNotFound;
    }

    srt::Error fileError(const fs::path &path, std::string_view what) {
        const auto code = fileErrorCode(path);
        if (code == srt::Error::FileNotFound) {
            return srt::Error(code, std::string(what) + " not found: " + stdc::path::to_utf8(path));
        }
        return srt::Error(code, "failed to open the " + std::string(what) + ": " +
                                    stdc::path::to_utf8(path));
    }

    void stripLineDecorations(std::string &line, bool first) {
        if (first && line.rfind("\xEF\xBB\xBF", 0) == 0) {
            line.erase(0, 3);
        }
        if (!line.empty() && line.back() == '\r') {
            line.pop_back();
        }
    }

    srt::Expected<void> openForReading(std::ifstream &file, const fs::path &path,
                                       std::string_view what, std::ios::openmode mode) {
        std::error_code status;
        if (fs::is_directory(path, status)) {
            return fileError(path, what);
        }
        file.open(path, mode);
        if (!file.is_open()) {
            return fileError(path, what);
        }
        return {};
    }

    srt::Expected<std::string> readWholeFile(const fs::path &path, std::string_view what) {
        std::ifstream file;
        if (auto opened = openForReading(file, path, what, std::ios::in | std::ios::binary);
            !opened) {
            return opened.takeError();
        }
        std::ostringstream buffer;
        buffer << file.rdbuf();
        auto text = buffer.str();

        // A file that grew while it was read is complete as far as this check is concerned, so
        // only a short copy is a failure.
        std::error_code sizeStatus;
        const auto expected = fs::file_size(path, sizeStatus);
        if (!sizeStatus && static_cast<std::uintmax_t>(text.size()) < expected) {
            return srt::Error(srt::Error::FileNotOpen,
                              "failed to read the " + std::string(what) + ": " +
                                  stdc::path::to_utf8(path));
        }
        return text;
    }

}
