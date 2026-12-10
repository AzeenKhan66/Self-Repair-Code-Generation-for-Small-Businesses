# Requirements — Agreement, validation, and repair

1. WHERE the user enables agreement checking, THE Workspace SHALL request five independent interpretations and record each reference requirement's match count.
2. WHEN fewer than three interpretations match a reference requirement, THE Workspace SHALL request clarification for that requirement.
3. WHEN the client requests validation, THE Workspace SHALL run requirement-tagged checks for supported rules in a network-disabled Docker container.
4. WHEN a supported check fails, THE Workspace SHALL apply one targeted correction and rerun the checks, with at most three repair cycles per validation run.
5. WHEN validation completes, THE Workspace SHALL retain initial and final test outcomes, coverage of the confirmed requirements, and repair history.
6. WHEN the primary provider fails during agreement checking in hybrid mode, THE Workspace SHALL obtain all five replacement samples from the local model.
