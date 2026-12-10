# Design — Agreement and sandbox validation

- The opt-in intake command samples Groq five times independently. The local matcher compares the samples against extracted reference requirements and keeps numbers and negation in the comparison. The first sample is a per-project comparison point. Match counts support review rather than model accuracy claims.
- The validation command regenerates the supported blueprint rules from confirmed requirements. It generates fixed business-rule templates and tests, runs them in a network-disabled Docker container, and applies an allowlisted correction to one failing rule per cycle. The orchestrator stores initial and final coverage, run results, and generated files with the project.
- Coverage uses all confirmed requirements as its denominator. The sandbox only covers the three implemented rules. Unmapped or failed requirements receive no passing coverage.

