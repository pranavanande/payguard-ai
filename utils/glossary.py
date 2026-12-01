"""Plain-English explanations of US healthcare payment terms used across PayGuard AI."""

GLOSSARY = {
    "Claim": "A bill a doctor, hospital, lab or supplier sends to the health plan after treating a patient. "
             "It lists what was done (procedure codes), why (diagnosis codes) and how much they are charging.",
    "Payer / health plan": "The organisation that pays the bill — a private insurer, or a government program "
                           "such as Medicare or Medicaid. PayGuard is built for the payer.",
    "Provider": "Whoever delivered the care and sends the bill: a physician group, hospital, clinic, lab or "
                "medical-equipment supplier.",
    "Member": "The patient covered by the health plan.",
    "Billed amount": "What the provider asks to be paid (their list price). In the US this is usually far "
                     "higher than what is actually paid.",
    "Allowed amount": "The price the health plan has agreed to pay for that service under its contract or fee "
                      "schedule. This is the real money at stake, so PayGuard measures exposure in allowed dollars.",
    "Pre-payment review": "Checking a claim before money goes out. Catching an error here avoids the cost and "
                          "effort of trying to recover money after it has been paid ('pay and chase').",
    "Improper payment": "A payment that should not have been made, or was made for the wrong amount — e.g. a "
                        "duplicate bill, a service billed at a higher level than performed, or missing records. "
                        "Not all improper payments are fraud; many are paperwork or coding errors.",
    "Improper payment rate": "Improper payments as a share of resolved claims. The US government publishes this "
                             "rate every year for Medicare and Medicaid, which gives a national benchmark.",
    "Commercial plan": "Private health insurance, usually provided through an employer.",
    "Medicare Advantage": "Private plans that deliver Medicare benefits to people aged 65+ (also called Medicare "
                          "Part C). The government pays the plan; the plan pays providers.",
    "Medicaid": "Joint federal–state program covering low-income adults, children and people with disabilities.",
    "CPT / HCPCS code": "Standard US codes that describe the service performed (e.g. 99213 = an office visit). "
                        "The code drives the price.",
    "ICD-10 code": "Standard code for the patient's diagnosis — the medical reason for the service.",
    "DRG": "Diagnosis Related Group. Hospitals are paid a fixed amount per inpatient stay based on its DRG; "
           "'with MCC' (major complication) versions pay much more.",
    "Prior authorization": "Approval the provider must get from the plan before certain expensive services "
                           "(surgery, MRI, equipment). Billing without it is a common reason for denial.",
    "Duplicate claim": "The same service, for the same patient, on the same day, billed more than once.",
    "Upcoding": "Billing a more expensive level of service than the records support — e.g. a short routine "
                "visit billed as a complex one, or a hospital stay billed with a complication that wasn't there.",
    "Unbundling": "Billing separately for parts of a service that should be billed as one combined code, "
                  "which inflates the total.",
    "Excessive units": "Billing more units (e.g. 15-minute therapy blocks, injections) than is plausible for "
                       "one visit.",
    "Missing documentation": "The medical records don't support the claim. This is the most common cause of "
                             "improper payments in Medicare nationally.",
    "Demographic mismatch": "A service that doesn't fit the patient — e.g. maternity care billed for a male "
                            "patient.",
    "Paid / Adjusted / Denied": "Review outcomes: paid in full; paid at a reduced amount after correction; "
                                "or not paid at all.",
    "Pending": "Recent claims that have not been paid yet and are waiting for PayGuard's pre-payment review.",
    "Submission lag": "Days between the date of service and the date the claim reached the plan. Unusually late "
                      "claims can signal problems, and every plan has a timely-filing deadline.",
}

ISSUE_EXPLAINED = {
    "Duplicate claim": "Same service billed twice",
    "Upcoding": "Billed at a higher, pricier level than performed",
    "Unbundling": "One service split into separate bills",
    "Excessive units": "Implausibly many units billed",
    "Missing documentation": "Records don't support the bill",
    "No prior authorization": "Required approval was never obtained",
    "Demographic mismatch": "Service doesn't fit the patient",
}

OUTCOME_EXPLAINED = {
    "Paid": "Paid in full",
    "Adjusted": "Paid a reduced amount",
    "Denied": "Not paid",
    "Pending": "Awaiting pre-payment review",
}

# Official US improper payment rates, FY 2025 (CMS Improper Payments Fact Sheet, Jan 2026)
US_BENCHMARKS = {
    "Medicare Advantage": (0.0609, "Medicare Part C, FY 2025"),
    "Medicaid": (0.0612, "Medicaid (PERM), FY 2025"),
    "Commercial": (0.0655, "No federal figure for private plans; Medicare fee-for-service FY 2025 shown as reference"),
}
BENCHMARK_SOURCE = ("CMS Fiscal Year 2025 Improper Payments Fact Sheet (Jan 2026): Medicare FFS 6.55%, "
                    "Medicare Part C 6.09%, Medicaid 6.12%.")
