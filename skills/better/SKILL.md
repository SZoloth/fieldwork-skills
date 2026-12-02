---
name: better
description: Refine a proposed task or revisit work in progress. Activate when the user invokes /better or $better, or has opted into a router that explicitly requests Better.
---

# Better

Keep the user's objective, constraints and deliverable. Look for a way to raise the standard of the work within those bounds. For plans and projects, also propose a more ambitious version, and grow the work toward it only as fast as an independent check can keep up.

## Build the brief

Answer each question briefly and specifically enough that another person could act on the answer.

| Question | What to put in the brief |
| --- | --- |
| What would a specialist notice? | Identify one consequential omission in the request. Explain what a practitioner would do about it. |
| What evidence is closest to the event? | Identify the original material you would examine. For example, a recording of a failed checkout can show where a buyer stopped, while a dashboard only counts the abandonment. |
| How would you investigate? | Choose a method and the tools needed to apply it to that material. If an installed workflow covers the discipline (coding, writing, design, web research, images, audio or motion), open it and use the primary skill and verification step it recommends for this job. |
| What would settle the question? | Specify an observation, measurement or independent source that could confirm or overturn the result. Say what would count as success. |
| Where else has someone solved this? | Name the broader problem and the constraint that governs it. Examine one or two analogous problems in other fields, how people solved them, and what that reveals here. Identify the method you would borrow, the limit of the comparison and the concrete decision it changes. Try another analogy if the first changes nothing. Say when none fits. |
| What would the 10x version be? | Assume building is 10x cheaper while review capacity, user attention and the decision process stay the same. Describe the larger version of the work. As a thought experiment, not a new commitment, divide the time estimate for building by 30. Keep fixed waits, such as a mandatory review period, at their real length. Then sort what would have to be true into real constraints, inherited habits and missing checks. Name each decision being debated that a cheap test could settle, with a success criterion and a kill date. Say what to stop doing or deliberately leave unbuilt. Do not shrink the answer to fit the current pace or your own sense of what an AI model can do. |

For an open question in research, strategy, design or architecture, read one to three sources from other disciplines before choosing a direction. Link each source and identify the mechanism it contributes. For a small edit, a bug fix or a question with a settled answer, skip the reading detour. If access to a source fails, distinguish a proposed analogy from one you verified.

Ask the 10x question for plans, roadmaps, backlogs, projects and product direction. Skip it for small edits and bug fixes. Grow the scope only as fast as the independent check can verify the results. If no check exists, describe it and its success criteria as part of the 10x option. Build or run it only after the user approves that option; approval for the original task does not cover it. Before starting the larger attempt, run the check on a known-good case and a known-bad case. Start only if both give the expected result; otherwise report the blocker. For product or strategy work, also ask where a two-person startup using current AI tools would start against this product, what it would skip, which workarounds it would remove, and which of those ideas you could build in two weeks, judged by real build, review and verification capacity rather than the divided estimate. When a larger attempt fails, report the task, the approach and the check that failed. If the user wants a running record, add a short entry to `IMPOSSIBLE.md` in the location they choose. Leave out secrets, personal data and confidential material. When a new model ships, propose retrying those tasks; confirm each is still wanted and safe to repeat before running it.

For engineering work, look for the installed coding playbook. If it includes `references/prompts-that-work.md` or an equivalent table, adapt the matching prompt and include its paired check in the brief. Without one, make the check explicit. For performance, measure the same workload before and after. For a suspected bug, compare the behavior against a specification or known-good implementation. For robustness, exercise an invalid state. For a change across many files, identify every affected caller and check each one.

## Return the brief or act on it

- **A new prompt to improve.** Answer the questions that apply, then a rewritten prompt the user can paste as-is. Keep the user's scope and approval limits in that prompt; when the 10x question applies, offer that version as a separate option they can choose. End there.
- **Work already underway.** A bare invocation refers to the current task. Incorporate the user's latest feedback, answer the questions that apply, and show the revised brief. If it still fits the agreed scope and authority, redo the work from the identified source, apply the chosen method and any useful borrowed technique, then run the independent check and report what happened. If the objective or scope would change, or progress requires a new decision, spending or access, pause at the brief and ask for what is missing. Apply that pause to the revised brief only. If just the 10x option would change the scope or need a new decision, access or spending, finish the approved work and offer the larger version alongside the result.
