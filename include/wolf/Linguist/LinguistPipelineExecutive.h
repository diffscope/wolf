#ifndef WOLF_LINGUIST_LINGUISTPIPELINEEXECUTIVE_H
#define WOLF_LINGUIST_LINGUISTPIPELINEEXECUTIVE_H

#include <synthrt/Core/ContribExecutive.h>

#include <wolf/Linguist/LinguistContrib.h>
#include <wolf/wolf_global.h>

namespace wolf {

    /// The provider-defined processing pipeline of one loaded linguist contribution.
    class WOLF_EXPORT LinguistPipelineExecutive : public srt::ContribExecutive {
    public:
        explicit LinguistPipelineExecutive(LinguistSpec &spec);
        ~LinguistPipelineExecutive();

        /// Marks the interval in which a session has enrolled this executive for a conversion.
        ///
        /// A stop request during that interval must apply to the batch that is about to start,
        /// even when the executive has not entered the running state yet. Hosts do not call these
        /// methods directly. A provider that does not implement them keeps the default behavior:
        /// a stop before the batch starts is ignored.
        virtual void claimStart() noexcept {
        }

        /// Ends the interval opened by claimStart().
        virtual void releaseStart() noexcept {
        }

        inline LinguistSpec &spec() const {
            return *ContribExecutive::spec().as<LinguistSpec>();
        }

    protected:
        /// Stops runtime activity retained by the linguist pipeline.
        srt::Expected<void> quit() override;

        /// Waits for runtime activity retained by the linguist pipeline.
        srt::Expected<void> wait() override;
    };

}

#endif // WOLF_LINGUIST_LINGUISTPIPELINEEXECUTIVE_H
