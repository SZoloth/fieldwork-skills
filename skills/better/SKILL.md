---
name: better
description: Refine a proposed task or revisit work in progress. Activate when the user invokes /better or $better, or has opted into a router that explicitly requests Better.
---

# Better

Keep the user's objective, constraints and deliverable. Look for a way to raise the standard of the work within those bounds.

## Build the brief

Answer each question briefly and specifically enough that another person could act on the answer.

| Question | What to put in the brief |
| --- | --- |
| What would a specialist notice? | Identify one consequential omission in the request. Explain what a practitioner would do about it. |
| What evidence is closest to the event? | Identify the original material you would examine. For example, a recording of a failed checkout can show where a buyer stopped, while a dashboard only counts the abandonment. |
| How would you investigate? | Choose a method and the tools needed to apply it to that material. If an installed workflow covers the discipline (coding, writing, design, web research, images, audio or motion), open it and use the primary skill and verification step it recommends for this job. |
| What would settle the question? | Specify an observation, measurement or independent source that could confirm or overturn the result. Say what would count as success. |
| Where else has someone solved this? | Name the broader problem and the constraint that governs it. Examine one or two analogous problems in other fields, how people solved them, and what that reveals here. Identify the method you would borrow, the limit of the comparison and the concrete decision it changes. Try another analogy if the first changes nothing. Say when none fits. |

For an open question in research, strategy, design or architecture, read one to three sources from other disciplines before choosing a direction. Link each source and identify the mechanism it contributes. For a small edit, a bug fix or a question with a settled answer, skip the reading detour. If access to a source fails, distinguish a proposed analogy from one you verified.

For engineering work, look for the installed coding playbook. If it includes `references/prompts-that-work.md` or an equivalent table, adapt the matching prompt and include its paired check in the brief. Without one, make the check explicit. For performance, measure the same workload before and after. For a suspected bug, compare the behavior against a specification or known-good implementation. For robustness, exercise an invalid state. For a change across many files, identify every affected caller and check each one.

## Return the brief or act on it

- **A new prompt to improve.** Give the five answers, then a rewritten prompt the user can paste as-is. End there.
- **Work already underway.** A bare invocation refers to the current task. Incorporate the user's latest feedback, give the five answers, and show the revised brief. If it still fits the agreed scope and authority, redo the work from the identified source, apply the chosen method and any useful borrowed technique, then run the independent check and report what happened. If the objective or scope would change, or progress requires a new decision, spending or access, pause at the brief and ask for what is missing.
