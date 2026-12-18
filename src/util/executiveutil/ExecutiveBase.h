#ifndef WOLF_EXECUTIVEUTIL_EXECUTIVEBASE_H
#define WOLF_EXECUTIVEUTIL_EXECUTIVEBASE_H

#include <atomic>
#include <cstdint>
#include <memory>
#include <utility>

#include "executiveutil/ExecutiveTask.h"

namespace wolf {

    /// Shared implementation of the task interface of every executive in this repository.
    ///
    /// ExecutiveTask specifies that interface and the five properties it must have. This class
    /// holds one instance of it, forwards the typed interface of \a Base to it, and adds the stop
    /// flag that stop() sets and that the task consumes after a run has returned.
    ///
    /// \a Base is the executive type of the contract (Executive, Executive, Executive
    /// or LinguistExecutive), and a derived class supplies runBatch() and every member that its
    /// contract declares beyond the task interface, such as initialize().
    ///
    /// The protected quit() and wait() hooks stop and wait for the task that this class owns.
    /// srt::ContribExecutive exposes them through recursive public stop() and waitForFinished()
    /// calls, which are also the path by which a caller stops a running conversion.
    ///
    /// \par Stopping
    /// stop() sets the flag. When a task is running, it also calls onStop() and requests that the
    /// task record the stop. A claimed batch that has not entered its task yet consumes the flag
    /// at the entry of runBatch().
    /// runBatch() reads stopRequested() at its own boundaries and returns the finished part, which
    /// the task then reports as Canceled. A stop request pending on entry cancels that batch,
    /// because the flag is consumed only after a run: a request that arrives between the check in
    /// the caller and the start of the batch is honored rather than cleared. A request left over
    /// from an earlier conversion cancels a batch that this class did not intend to cancel, and
    /// this class detects that case and runs the batch again (A73, A76). After every run,
    /// onSettled() is called and the flag is consumed, so that a stop intended for one run does not
    /// cancel the next run.
    ///
    /// A stop that races with the task's settlement is discarded when settlement already consumed
    /// the stop flag, so it cannot leak into the next run.
    ///
    /// \par Destruction
    /// A base class destructor runs after the members of the derived class are destroyed, and
    /// this class therefore cannot wait for a run on their behalf. A derived class whose
    /// runBatch() reads its own members calls quit() and then wait() at the start of its
    /// destructor. This destructor repeats the barrier for a derived class without such members.
    ///
    /// This header is internal to the repository and is not installed.
    template <class Base, class Input, class Result>
    class ExecutiveBase : public Base {
    public:
        using Batch = srt::Expected<std::unique_ptr<Result>>;

        srt::Expected<std::unique_ptr<Result>> start(const Input &input) override {
            return m_task.run(input);
        }

        srt::Expected<void> startAsync(std::shared_ptr<const Input> input,
                                       typename Base::AsyncCallback callback) override {
            return m_task.runAsync(std::move(input), std::move(callback));
        }

        srt::ITask::State state() const noexcept override {
            return m_task.state();
        }

        /// Marks the interval in which a session has enrolled this executive for one batch.
        ///
        /// The interval starts before the typed start() is called, so a stop request that arrives
        /// between enrolment and the task's Running state still reaches runBatch().
        void claimStart() noexcept {
            m_startClaimed.store(true, std::memory_order_release);
        }

        /// Ends the interval opened by claimStart().
        void releaseStart() noexcept {
            m_startClaimed.store(false, std::memory_order_release);
        }

    protected:
        srt::Expected<void> quit() override {
            const auto settled = m_settleGeneration.load(std::memory_order_acquire);
            const bool claimed = m_startClaimed.load(std::memory_order_acquire);
            if (!claimed && m_task.state() != srt::ITask::Running) {
                return {};
            }
            // Publish the flag before reading the state. A batch that has not started checks the
            // flag after its task publishes Running, so either that check sees this write or this
            // read sees Running and requests the stop below.
            m_stopRequested = true;
            if (m_settleGeneration.load(std::memory_order_acquire) != settled) {
                // The run settled while this call was deciding. Its settlement consumed the flag,
                // so remove the write that arrived after the exchange.
                m_stopRequested.store(false, std::memory_order_release);
                return {};
            }
            if (m_task.state() != srt::ITask::Running) {
                // The batch has been enrolled but has not entered its task yet. The stop flag is
                // consumed at the entry of runBatch(); there is no running task to stop.
                return {};
            }
            onStop();
            return m_task.stop();
        }

        srt::Expected<void> wait() override {
            return m_task.waitForFinished();
        }

        template <class... Args>
        explicit ExecutiveBase(Args &&...args)
            : Base(std::forward<Args>(args)...),
              m_task([this](const Input &input) { return runBatch(input); },
                     [this] {
                         m_settleGeneration.fetch_add(1, std::memory_order_acq_rel);
                         m_startClaimed.store(false, std::memory_order_release);
                         onSettled();
                         return m_stopRequested.exchange(false);
                     }) {
        }

        ~ExecutiveBase() {
            (void) quit();
            (void) wait();
        }

        /// Executes the body of one run. It is called on the thread that runs the task and never
        /// during construction or destruction, and the virtual dispatch is therefore always
        /// resolved.
        virtual Batch runBatch(const Input &input) = 0;

        /// Called by stop() after the flag is set and before the task records the stop. An
        /// executive whose runBatch() can block between boundaries interrupts the run here.
        virtual void onStop() {
        }

        /// Called once after every run, before the stop flag is consumed.
        virtual void onSettled() {
        }

        /// Returns whether a stop is pending for the current run.
        bool stopRequested() const noexcept {
            return m_stopRequested.load();
        }

        /// Returns the flag itself, for a callee that polls it at its own boundaries.
        const std::atomic_bool &stopFlag() const noexcept {
            return m_stopRequested;
        }

    private:
        std::atomic<std::uint64_t> m_settleGeneration{0};
        std::atomic_bool m_startClaimed = false;
        std::atomic_bool m_stopRequested = false;

        /// Declared last, so that it is destroyed first and its wait completes before the flag is
        /// destroyed.
        ExecutiveTask<Input, Result> m_task;
    };

}

#endif // WOLF_EXECUTIVEUTIL_EXECUTIVEBASE_H
