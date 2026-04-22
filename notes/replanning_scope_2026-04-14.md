# Replanning Scope Note

Current project scope is:

- online feedback-driven replanning
- loop detection and graceful stop conditions
- QA summary generation for humans

Current project scope is **not**:

- automatic QA-to-retraining
- self-updating model training during runtime
- automatic fine-tuning triggered by a single run result

In short:

`run -> feedback -> replanning -> stop/report`

and **not**:

`run -> QA report -> automatic retraining -> redeploy`

Training scripts are kept only as separate offline research utilities for later work.
They are not part of the runtime pipeline in the current study.
