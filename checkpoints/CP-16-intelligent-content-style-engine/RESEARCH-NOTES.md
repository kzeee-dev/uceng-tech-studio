# CP-16 — Research Notes

## Gemini structured generation

Primary reference: [Google Cloud Gemini structured output](https://docs.cloud.google.com/gemini/platform/models/capabilities/control-generated-output).

Implementation guidance:
- Prefer the Gemini API structured response contract (application/json plus response_schema) for scene plans, adaptation proposals, and production packs rather than asking for free-form JSON in prose.
- Describe the purpose of each schema field and mark required fields explicitly.
- Keep schemas concise and avoid unsupported/overly complex constraints; Google documents a supported subset of schema fields.
- Still validate parsed output on the backend. Enforce application invariants (style IDs, scene counts, duration limits, locked fields, allowed enums) independently of model output.
- If schema-constrained generation is not available for the configured model or SDK version, use strict local validation and bounded retry rather than trusting JSON mode alone.

## Prompt design

Primary reference: [Google Cloud Gemini prompt design strategies](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/prompts/prompt-design-strategies).

Implementation guidance:
- Use an iterative, test-driven prompt workflow. A prompt change is not accepted based on a single attractive sample.
- Separate objective, persona, context, instructions, constraints, examples, and response format.
- Provide concrete audience, platform, duration, content intent, research context, style profile snapshot, and channel lock rules.
- Keep narrative writing and editorial evaluation as distinct steps so the reviewer can challenge weak hooks, repetition, unsupported claims, and missing payoff.
- Maintain regression examples across different genres, not only technology scripts.

## Muse integration boundary

Muse is a manually operated external production tool in this project. No official API capability or exact control support has been verified for this integration. Therefore the application exports human-readable creative instructions and explicitly marks settings that require manual confirmation in Muse. It must not claim that a selected subtitle font, aspect ratio, watermark, transition, or audio mix was automatically applied.

## Research status

These notes record design decisions based on the linked official documentation. They do not prove live model quality, model availability, pricing, or successful end-to-end Muse production.