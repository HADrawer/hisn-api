# Guardian authorization: production design gate

Real child-data ingestion remains disabled. The synthetic pairing checkbox,
account email, device possession, invitation code and parent approval are not
proof of guardianship, and the development fixtures must never be treated as
production consent.

Before any real-data feature is enabled, complete a jurisdiction-specific legal
and child-safety review, including the child's age and applicable rights.
Select an independently reviewed verification method appropriate to that
jurisdiction and risk; verify both the adult's identity and their authority in
relation to the particular child. Store only a minimal verification result,
provider reference, scope and timestamps; set retention and deletion periods
and avoid retaining identity documents unless required. Provide a safe manual
review and appeal path. A third-party verification provider must be assessed
for data handling and security.

Present age-appropriate notices to the child and adult before collection;
explain categories, recipients, retention, limitations and how to stop.
Keep all categories off until the verified authorization and separately scoped
consent are recorded server-side. Bind the authorization to the specific
relationship, device and categories; record changes and revocation. Enforce the
current authorization transactionally for every upload, including retries and
background work. Make revocation stop new transfers and support deletion and
retention controls. Do not send private assistant conversations, wellbeing
disclosures or messages to parents. Provide routes to safe support that do not
assume the parent is safe.

This design is not implemented and does not establish legal compliance. For
the US, consult applicable FTC guidance on verifiable parental consent; for the
UK, review the ICO children's code and parental-controls guidance. Other
jurisdictions may impose different requirements.

References: https://www.ftc.gov/business-guidance/resources/complying-coppa-frequently-asked-questions
and https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/childrens-information/childrens-code-guidance-and-resources/age-appropriate-design-a-code-of-practice-for-online-services/11-parental-controls/ .
