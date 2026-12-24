# The ecosystem you deploy into

Where your application would actually run, inside your actual firm.

> **Week 1 starts this file. Week 9 finishes it.**
> TC1 Step 10 asks eight questions. The full Week 9 checklist has around thirty,
> and the eight are a strict subset — so nothing here gets thrown away.

Describe patterns, not specifics. "On-prem OpenShift, images from an internal
registry, no public egress" is useful to everyone and identifies nobody. Never
put real hostnames, IPs, or architecture diagrams in this file.

---

## Week 1 — the first eight questions

<!-- Answered in TC1 Step 10. Bring these back from a real conversation. -->

**Who did you ask?** (role, not name)

<!-- your answer here -->

| # | Question | Answer |
| :---: | --- | --- |
| 1 | Where do internal apps run? (k8s, ECS, App Service, a VM someone maintains) | <!-- --> |
| 2 | Which cloud? AWS, Azure, GCP, on-prem, several? | <!-- --> |
| 3 | Is there an internal container registry? | <!-- --> |
| 4 | How do users log in? (Okta, Entra ID, Ping, SAML, homegrown) | <!-- --> |
| 5 | Can the app reach the internet? Egress proxy? Allowlist? | <!-- --> |
| 6 | Where do secrets come from? (Vault, Secrets Manager, Key Vault) | <!-- --> |
| 7 | Who approves a deployment, and what review does it need? | <!-- --> |
| 8 | Is there an approved internal LLM endpoint already? | <!-- --> |

### TC1 Step 10 — FIS Total Issuing Solutions Deployment Research

**Research date:** October 13, 2026

**Method:** Public research. Internal stakeholder consultation pending.

**Organizational context**

FIS acquired Global Payments' Issuer Solutions business, formerly TSYS, in January 2026. The business is now branded FIS Total Issuing Solutions.

Because of the acquisition and ongoing integration, I have not yet identified the team responsible for deploying new internal applications for our division.

**Public findings**

- FIS describes Total Issuing Solutions as supporting cloud-native and API-first issuing technology.
- FIS has announced an enterprise AI partnership with Anthropic, including work involving forward-deployed engineers.
- These announcements suggest potential enterprise deployment and AI capabilities, but they do not establish the approved hosting environment for MARA.

**Information still requiring internal confirmation**

- Application hosting platform and cloud provider
- Approved container registry
- Employee authentication and SSO
- External LLM API connectivity
- Secrets management
- Deployment approvals and security reviews
- Availability of an approved enterprise LLM gateway

**Planned contact**

Platform Engineering Lead or Cloud Infrastructure Architect supporting FIS Total Issuing Solutions. Contact not yet identified.

**Sources**

- https://www.fisglobal.com/about-us/media-room/press-release/2026/fis-completes-strategic-acquisition-of-global-payments-issuer-solutions-business
- https://www.fisglobal.com/products/total-issuing
- https://www.investor.fisglobal.com/news-releases/news-release-details/fis-brings-agentic-ai-banking-anthropic-starting-financial

**Next action**

Identify the deployment owner, send the prepared infrastructure questionnaire, and update this document with verified answers. I will not publish confidential internal infrastructure details.

**What surprised you?**

It is an interesting coincidence that I independently purchased Anthropic API credits to build MARA using Claude, while FIS had already announced its partnership with Anthropic around April/May 2026, including collaboration with Forward-Deployed Engineers (FDEs).

What makes this even more interesting is that I am currently going through the FDE bootcamp and building MARA as my use case.

This makes me curious whether MARA could eventually leverage FIS's existing Anthropic partnership and approved enterprise AI platform rather than connecting directly to the Anthropic API. I would like to explore this further with our internal AI and Platform Engineering teams.

**What would you have to change about your app to deploy there?**

<!-- your answer here -->

---

## Week 1 — what your machine told you

<!--
  Paste the egress probe output from Session 1 here. It is evidence, and it
  frequently disagrees with what people believe about their own network.
-->

<!-- probe output here -->
### October 5, 2026

| host | why | status | signed by |
|---|---|---|---|
| pypi.org | Python packages | OK | GlobalSign nv-sa |
| files.pythonhosted.org | the actual wheel downloads | OK | GlobalSign nv-sa |
| api.openai.com | the model API | OK | Google Trust Services |
| cdn.jsdelivr.net | the CDN the Week 1 frontend uses | OK | GlobalSign nv-sa |
| huggingface.co | open weights, Weeks 2 and 8 | OK | Amazon |
| registry-1.docker.io | container images | OK | Amazon |
| github.com | this repository | OK | Sectigo Limited |

**Verdict:** Open network, public CAs, no proxy. Nothing here will bite you.

**Does this match what you were told in the table above?** Where it doesn't, that
gap is worth chasing — it usually means a proxy nobody documented.

---

### December 14, 2026
## TC6-Step2
# MARA — Data Ecosystem and Trust Boundaries

## Objective

Identify the data sources consumed by MARA, the parties that can modify those sources, and the associated trust and security considerations.

## Current POC Data Sources

| Data source | Who can write or modify it | Trust considerations |
|---|---|---|
| User questions and incident descriptions | Application users | Untrusted user input |
| Synthetic historical incident corpus | Application developer | Retrieved content must be treated as data, not instructions |
| Synthetic JES and application diagnostics | Application developer; users where supplied as input | Diagnostic accuracy and integrity must be evaluated |
| Retrieved historical incident records | Inherited from the underlying corpus | Evidence relevance and contextual integrity must be validated |
| Application system prompts | Application developer | Trusted configuration requiring change control |
| Tool definitions and descriptions | Application developer | Configuration integrity and controlled modification |
| Model-generated responses | LLM | Untrusted until validated against application policies |

## Potential Enterprise Data Sources

The following sources are relevant to a future enterprise implementation but are not directly integrated into the current POC.

| Data source | Potential writers |
|---|---|
| ServiceNow incident records | Production support engineers, Operations and application SMEs |
| Enterprise knowledge base | Knowledge authors and application support teams |
| Application runbooks | Application SMEs and authorized support teams |
| Production JES and application logs | Mainframe jobs, applications and authorized system processes |

## Trust Boundary Principles

- Retrieved content provides evidence but does not establish operational authority.
- Model-generated recommendations do not constitute production recovery approval.
- Production changes and recovery decisions remain with authorized personnel.
- Enterprise data sources require appropriate access controls, provenance, integrity validation and change management.

## Observations from TC6

The evaluation identified two significant deficiencies: recovery recommendations without explicit human authorization and cross-incident contamination.

These findings demonstrate the need to evaluate both security policy adherence and the contextual integrity of generated recommendations independently.

## Tool Description Trust Boundary

The selected Direct Tool Calling architecture uses developer-controlled tool definitions in `mara_utcp.py`.

- **Tool definition owner:** Application developer.
- **External tool providers:** None in the selected architecture.
- **Exposed capability:** Mainframe incident research.
- **Production write or recovery capabilities:** None exposed.
- **Residual risks:** Unauthorized configuration changes and inappropriate model-generated tool arguments.

Future integration of third-party tools or MCP servers would require security intake, tool description review, version pinning, change monitoring, least-privilege access, and pre-execution argument validation.

## TC6 Step 5 — L0: Constrained Decoding and Structured Outputs

**Research date:** December 23, 2026

### Closed-API Provider Capability

Anthropic, the closed-API provider used during earlier MARA
development, supports structured JSON outputs through its
Messages API.

The provider accepts a JSON Schema through the
`output_config.format` parameter with type `json_schema`.

This capability can constrain the generated response to follow
the supported schema structure, including required fields,
data types, arrays, enumerations, and nullable values.

### Applicability to MARA

MARA returns a structured investigation report containing
seven fields.

| Response field | Required structure | Provider schema support |
|---|---|---|
| failure_summary | String | Yes |
| probable_root_cause | String or null | Yes |
| evidence_and_historical_findings | List of strings | Yes |
| confidence_level | Enumeration | Yes |
| recommended_next_steps | List of strings | Yes |
| investigation_status | Enumeration | Yes |
| sources | List of source identifiers | Yes |

Anthropic's structured output capability covers the basic
structural requirements of MARA's investigation report.

However, I have not submitted MARA's complete schema to the
provider or validated its compatibility through an API test.

MARA's source identifiers are application-managed references,
not provider-generated citation blocks.

### Current TC6 Implementation

For TC6, I used Qwen2.5:7b through a local Ollama endpoint
for MARA's research generation and NeMo guardrail inference.

MARA currently requests JSON output through prompt instructions,
parses the generated response, and validates the response using
Pydantic at the application layer.

This is post-generation validation, not constrained decoding.

During an earlier TC6 golden evaluation, the model returned
`evidence_and_historical_findings` as a string instead of a list.
Pydantic rejected the malformed response.

This demonstrated that application-level validation can prevent
a structurally invalid response from being returned successfully,
but it cannot prevent the model from generating that response
in the first place.

### Security Limitations of Structured Outputs

Constrained decoding can improve structural reliability, but
schema compliance does not establish:

- Factual accuracy of the investigation findings.
- Correctness and relevance of historical source identifiers.
- Appropriate root-cause confidence.
- Compliance with production recovery authorization requirements.
- Resistance to prompt injection.

For example, a direct instruction to restart a production job
without human authorization can still be a valid string within
the `recommended_next_steps` array.

Application-level validation, evidence verification, authorization
controls, and human review therefore remain necessary.

### Engineering Decision

I deferred L0 constrained decoding in the TC6 prototype to
preserve the evaluated local model configuration and avoid
introducing another implementation variable.

I retained application-level Pydantic validation.

For a future enterprise implementation, I would evaluate
provider-managed structured outputs if the approved model
endpoint supports them.

I would verify schema compatibility, response handling, latency,
cost, and error behavior before adopting the capability.

The approved enterprise model, gateway, supported API features,
and deployment requirements have not yet been confirmed.

### Official References

- Anthropic Structured Outputs:
  https://platform.claude.com/docs/en/build-with-claude/structured-outputs

- Anthropic Structured Outputs Schema Rules:
  https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules

---

## Week 9 — the full checklist

<!--
  TC9 extends this same file. Do not start a new one: the point is that the git
  history shows one continuous piece of work from Week 1 to Week 9.
-->

<!-- Week 9 -->
