# BoxWeave skill capability expansion

## Objective and boundaries

Investigate and deliver useful task-oriented Agent Skills for product users and BoxWeave developers. Start from the four canonical skills and the five candidate directions (usage, diagnostics, knowledge, MCP development, CI optimization). Eight total skills is an initial hypothesis, not an acceptance target. Merge, split, defer or remove redundant guidance when evidence warrants. Do not expand the product API, permission model, mandatory startup/learning workflow, or automatic telemetry merely to distribute skills. Keep original contracts and historical records; do not change required acceptance to make an evaluation pass.

Starting v1: `7b0fe35d36e439ad32eaffa10489e354730a782e`. Product users with a connected controller but no source checkout are a separate target from repository developers. A skill locator or MCP discovery result is not authority to act. Use actual installed schemas and capabilities, not assumed parity across clients.

## Adaptive development plan

| Phase | Initial scope |
| --- | --- |
| P0 | Investigate task boundaries, current assets, actual clients and distribution, competing architectures, and representative acceptance cases. |
| P1 | Product usage and knowledge navigation; decide whether one skill suffices. |
| P2 | Runtime diagnostics and original-effect recovery; distinguish from task resume and verification. |
| P3 | MCP interface development, schema/docs synchronization and relevant checks. |
| P4 | CI efficiency analysis, cost and evidence reuse; distinguish from correctness verification. |
| P5 | Cross-skill integration, ambiguous triggers, delivery/accessibility and repair of earlier phases. |
| P6 | Comparative evaluation of useful outcomes, wrong/missed recommendations, overhead and no-skill paths. |
| P7 | Final condensation, relevant CI and delivery review. |

At each phase, use the actual findings and current source to update the remaining plan in this PR, including scope/order changes, deferred work and necessary repairs to earlier implementations. Record material decisions in the existing plan/PR, not another mandatory daily workflow. If an earlier assumption fails, correct it and repeat affected checks rather than preserve the plan or add workarounds. Batch useful changes, reuse scoped evidence, advance independent tasks during waits, and distinguish pending/unavailable evidence from PASS. Keep one canonical skill body per identity; compatibility locators must not create independent copies. No fixed number of skills, mandatory global skill chain, automatic merge or publication.

## P0 status

Started. The initial architecture is exploratory; no skill implementation has been approved as a final design. Research will compare existing guides and tools against representative tasks, practical client access and progressive disclosure, and update later phases before implementation.
