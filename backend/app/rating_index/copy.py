"""Every sentence in the Rating Index report, as data.

Sentences quoted from Bob's Sample report.pdf are word for word. Sentences we
wrote ourselves are listed in REVIEW_WITH_BOB until Bob approves them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

TAGLINE = "Rating Excellence in Homeowners Associations"
TITLE = "Rating Index Score Report"
COVER_COPYRIGHT = "Copyright © {year}, Rating Index Inc."
FOOTER_COPYRIGHT = "Copyright © {year}, Rating Index Inc."
ALL_RIGHTS = "All Rights Reserved"
PATENT = "Patent Pending, All Rights Reserved"

DISCLAIMER = (
    "Each HOA's rating situation is unique. Results may vary, and Rating Index Inc. makes no guarantee of any "
    "particular result. The information in this report is intended for general informational purposes only, and is not to "
    "be construed as legal, tax, accounting, or other professional advice. As such, it should not be used, or relied "
    "upon, as a substitute for seeking professional legal, tax, accounting, or other advice. All information in this "
    "report is provided \"as-is\" with no guarantee of completeness, accuracy, timeliness, or other results obtained "
    "from its use. In no event is Rating Index Inc., its Affiliates, or their agents or employees liable to you or anyone "
    "else for any decision made or action taken in reliance on the information in this report. \"Affiliate\" means any "
    "entity that directly or indirectly owns or controls, is owned or controlled by, or is under common ownership or "
    "common control of the party in question."
)

GUARANTEE = (
    "When emphasizing the importance of quality in an HOA, the Rating Index report encourages potential customers "
    "to seek out the best services for the ownership to manage and operate the HOA.",
    "Rating Index Inc. guarantees to give direction and guidance as to how our clients have performed in the past and "
    "direct areas of general improvement specific to the Rating Index Scoring algorithm and scoring system in relation "
    "to the current items reporting. As the systems and reporting services evolve, so too will our rating index score "
    "advisement and overall general guidance.",
    "This is a loaded question, Rating Index Inc. cannot truthfully guarantee specific results, any more than an "
    "attorney guaranteeing a particular legal outcome. It is also important to note that we cannot promise a "
    "particular rating index score result within a certain time frame since every client file and rating scoring report is "
    "different.",
    "There are no guarantees involved with our services offered or Service Levels. It is important to understand that a "
    "Rating Score Service Organization cannot guarantee results within a certain time frame or score improvement. "
    "No rating score repair company should ever guarantee a removal or success, they are not being honest with you. "
    "Rating Index Inc's 45 years of combined industry experience and its good name are assurances that your file will "
    "be fully serviced and handled in a responsible and professional manner at all times.",
)

SCORING_INTRO = (
    "The scoring system for RII is similar to personal credit rating systems in that a singular score or rating number "
    "will be generated which represents the aggregate of the scores of each of the five categories that comprise a "
    "rating. The scoring range is from 0-1000 with all but the most feeble HOAs receiving a minimal score of 400. "
    "While a perfect score is achievable by extraordinarily run HOAs, a score of 900 or above represents an "
    "excellently run HOA. The following table relates scores to the quality of the HOA:"
)
AGGREGATE = "Based on the factors as described below, the aggregate rating for this HOA is: "

RISK_INTRO = (
    "By assessing risk in homeowner's associations, the RII Rating helps lenders, consumers and "
    "service providers identify liabilities and opportunities."
)
SEVEN_AREAS_INTRO = "Seven critical areas are analyzed and evaluated:"
SEVEN_AREAS = (
    "Financial Stability",
    "Owner-Occupancy Ratio",
    "Corporate Governance",
    "Lawsuits",
    "Special Assessments",
    "Physical Condition",
    "Environmental Influences",
)
COMPONENTS_LINE = (
    "Each component is individually weighted and more than 35 combined unique "
    "points are examined and scored on the individual association."
)
BELOW_GOOD_HEAD = "An RII Rating below 'Good' may indicate higher risk:"
BELOW_GOOD_BODY = (
    "Buyers may be obligated to pay unexpected and unbudgeted assessments "
    "in the near term, affecting their ability to repay their mortgage."
)

RATING_INTRO = (
    "The overall score for this HOA is: {total}. This rating is the aggregate of five categories: Visual, Property, "
    "Operating, Administrative and Reserve."
)
CATEGORY_SCORE = " The score for this HOA in this category is: {percent}%."
# The sample's Rating section order.
RATING_ORDER = ("visual", "property", "operating", "administrative", "reserve")
CATEGORY_RATING = {
    "visual": (
        "The Visual category rates how an HOA appears, its walking score within the neighborhood, how well units sell "
        "for in relation to other properties in the city, and other factors. A top score means that the location of this HOA "
        "is ideal and the upkeep has been superior."
    ),
    "property": (
        "The Property Characteristics category measures various attributes of the HOA and its ownership. A top score "
        "means that the HOA is not exposed to excessive ownership by any one owner, that the rental ratio is not too "
        "high, that foreclosures don't exist within the HOA, etc."
    ),
    "operating": (
        "The Operating category rates how effectively the HOA is being managed from a financial perspective. A top "
        "score in this category means that the HOA is being responsibly run."
    ),
    "administrative": (
        "The Administrative category contains those items related to documentary requirements of an HOA. The "
        "governing documents of the HOA need to exist and be up to date in order to receive the full score."
    ),
    "reserve": (
        "The Reserve category is perhaps the truest indicator of the overall health of the HOA and thus is more heavily "
        "weighted than other categories in this system."
    ),
}

# Report insights: categories at 100%, in the sample's order.
POSITIVES = {
    "administrative": ("HOA Documentation and Administration", "Up to date HOA documents, minutes, tax returns"),
    "visual": ("Visual Look", "Overall appearance and location are desirable"),
    "operating": ("Operational", "This HOA generally operates according to best practices"),
    "property": ("Property Characteristics", "Ownership, rentals and legal standing are in good order"),
    "reserve": ("Reserves", "Reserves are well funded and follow the plan"),
}

PROJECTION_INTRO = (
    "Based on the data for this HOA, the following reserve projection analysis has been generated. Based on current "
    "projections, this HOA's reserve account will {trend} over the next {years} years. The following graph, illustrates this:"
)
PROJECTION_TABLE_INTRO = "The following table details a {years}-year, reserve projection analysis:"
NO_PROJECTION = (
    "A reserve projection needs this HOA's budget and reserve study. Add both to the HOA to include the "
    "10-year projection in this report."
)

RATING_SPECIFICS_INTRO = "The following graph illustrates this rating for {year}:"
CATEGORY_CHART_INTRO = "The following graph illustrates the rating for this category for {year}:"
CATEGORY_HISTORY_REASON = "Issues reported in earlier years still weigh on the score for this category."

IMPROVEMENT = "A rating of {total} is characterized as {band} in the RII system."
IMPROVE_ONE = " The one category in this rating that can be improved is: {names}."
IMPROVE_MANY = " The {count} categories in this rating that can be improved are: {names}."
IMPROVE_NONE = " Every category in this rating received a top score."

CONCLUSION_LEAD = "The biggest contributor to the RII score is the {label} category. "  # the sample's, for Reserve
CONCLUSION_WEAKEST = "The {label} category lost the most points in this rating. "
CONCLUSION = {
    "reserve": (
        "Ratings for HOAs that fail to effectively manage their reserve account reflect negatively on their score. "
        "This HOA needs to improve the management of its reserve account and doing so will raise its score."
    ),
    "administrative": (
        "Ratings for HOAs that let their governing documents lapse reflect negatively on their score. "
        "This HOA needs to bring its documents up to date and doing so will raise its score."
    ),
    "operating": (
        "Ratings for HOAs that fail to manage their finances responsibly reflect negatively on their score. "
        "This HOA needs to improve its financial management and doing so will raise its score."
    ),
    "visual": (
        "Ratings for HOAs whose upkeep falls behind reflect negatively on their score. "
        "This HOA needs to improve its upkeep and doing so will raise its score."
    ),
    "property": (
        "Ratings for HOAs with ownership or legal risks reflect negatively on their score. "
        "This HOA needs to reduce these risks and doing so will raise its score."
    ),
}
CONCLUSION_TOP = (
    "This HOA received a top score in every category. Keeping its current practices in place will keep its score high."
)
APPENDIX_INTRO = "This appendix includes the graphs of the categories for which this HOA received a top score."


@dataclass(frozen=True)
class MetricCopy:
    headline: str  # Report insights, negative factor title
    factor: str  # Report insights, negative factor line
    reason: str  # the category's own section
    advisory: Optional[str] = None  # only where an owner faces risk


_HIT = ", its score will be negatively affected."
_HIGHER_FEES = "could lead to higher HOA fees or a special assessment."

METRIC_COPY = {
    "adm_ccrs": MetricCopy("CC&Rs", "The HOA's CC&Rs are missing or out of date",
                           "When an HOA's CC&Rs are missing or out of date" + _HIT),
    "adm_bylaws": MetricCopy("Bylaws", "The HOA's bylaws are missing or out of date",
                             "When an HOA's bylaws are missing or out of date" + _HIT),
    "adm_articles": MetricCopy("Articles of Incorporation", "The Articles of Incorporation are missing or out of date",
                               "When an HOA's Articles of Incorporation are missing or out of date" + _HIT),
    "adm_rules": MetricCopy("Rules & Regulations", "The Rules & Regulations are missing or out of date",
                            "When an HOA's Rules & Regulations are missing or out of date" + _HIT),
    "adm_sos_statement": MetricCopy("Statement of Information", "The Statement of Information is not stamped and current",
                                    "When an HOA's Statement of Information is not stamped and current" + _HIT),
    "adm_dre": MetricCopy("DRE", "The DRE document is not officially stamped",
                          "When an HOA's DRE document is not officially stamped" + _HIT),
    "adm_minutes": MetricCopy("Minutes", "The HOA does not keep its required minutes",
                              "When an HOA does not keep its required minutes" + _HIT),
    "adm_reserve_study": MetricCopy("Reserve Study", "The reserve study is out of date",
                                    "When an HOA's reserve study is out of date" + _HIT,
                                    "An out of date reserve study can hide repair costs, which " + _HIGHER_FEES),
    "adm_pro_forma": MetricCopy("Pro-Forma Budget", "This year's pro-forma budget has not been prepared",
                                "When an HOA has not prepared its pro-forma budget" + _HIT),
    "adm_tax_returns": MetricCopy("Tax Returns", "The HOA's tax returns were not filed on time",
                                  "When an HOA does not file its tax returns on time" + _HIT,
                                  "Late tax returns could lead to penalties that are paid from HOA fees."),
    "op_insurance": MetricCopy("Insurance", "The HOA's insurance is not adequate",
                               "When an HOA's insurance is not adequate" + _HIT,
                               "An uninsured loss " + _HIGHER_FEES),
    "op_budget_professional": MetricCopy("Operating Budget", "The operating budget was not prepared by a professional",
                                         "When an HOA's operating budget is not prepared by a professional" + _HIT),
    "op_reserve_money": MetricCopy("Reserve Money Allocated", "No money is being allocated to the reserve",
                                   "When an HOA allocates no money to its reserve" + _HIT,
                                   "Without reserve contributions, major repairs " + _HIGHER_FEES),
    "op_bills_on_time": MetricCopy("Operating Financial", "The HOA does not pay its bills on time",
                                   "When an HOA does not pay its bills on time" + _HIT,
                                   "Late bills could lead to fees and service interruptions that owners pay for."),
    "op_income_loss": MetricCopy("Income/Loss", "The HOA's income does not cover its expenses",
                                 "When an HOA's income does not cover its expenses" + _HIT,
                                 "An operating shortfall " + _HIGHER_FEES),
    "op_reserve_allocation": MetricCopy("Reserve Allocation", "Reserve contributions will not fully fund the reserve",
                                        "When an HOA's reserve contributions will not fully fund the reserve" + _HIT,
                                        "Contributions that fall short of the funding plan leave less in reserve when major repairs come due."),
    "op_cpa_review": MetricCopy("CPA Review", "A qualified CPA has not reviewed the financials",
                                "When a qualified CPA has not reviewed an HOA's financials" + _HIT),
    "op_delinquency": MetricCopy("Delinquencies", "Delinquencies exceed 3% of fees collected",
                                 "When delinquencies exceed 3% of the fees an HOA collects" + _HIT,
                                 "High delinquencies could shift costs to the owners who pay on time."),
    "op_professional_mgmt": MetricCopy("Professional Management", "The HOA is not professionally managed",
                                       "When an HOA is not professionally managed" + _HIT),
    "vis_overall_look": MetricCopy("Overall Look", "The buildings and grounds need upkeep",
                                   "When an HOA's buildings and grounds need upkeep" + _HIT,
                                   "Deferred upkeep could lead to higher repair costs and lower unit values."),
    "vis_walk_score": MetricCopy("Walking Score", "The HOA's walking score is low",
                                 "When an HOA's walking score is low" + _HIT),
    "vis_location": MetricCopy("Location", "Unit values trail the city median",
                               "When unit values in an HOA trail the city median" + _HIT),
    "prop_insurance": MetricCopy("Insurance", "The HOA has no insurance",
                                 "When an HOA has no insurance" + _HIT,
                                 "An uninsured loss " + _HIGHER_FEES),
    "prop_litigation": MetricCopy("Litigation", "This HOA is involved in a current litigation",
                                  "When an HOA is in litigation, its score will be negatively affected.",
                                  "The risk of a litigation loss could potentially result in higher HOA fees or a special assessment."),
    "prop_foreclosures": MetricCopy("Foreclosures", "There are foreclosures within the HOA",
                                    "When an HOA has foreclosures" + _HIT,
                                    "Foreclosures could reduce fee collections and unit values."),
    "prop_code": MetricCopy("Code Conformance", "Some buildings do not conform to current code",
                            "When an HOA's buildings do not conform to current code" + _HIT,
                            "Required code upgrades " + _HIGHER_FEES),
    "prop_owner_concentration": MetricCopy("Ownership consolidation", "A single owner holds 10% or more of the units",
                                           "When a single owner holds 10% or more of an HOA's units" + _HIT,
                                           "If a large owner stops paying, other owners could have to cover the shortfall."),
    "prop_rentals": MetricCopy("Rentals", "Rentals make up 20% or more of the units",
                               "When rentals make up 20% or more of an HOA's units" + _HIT),
    "prop_economic": MetricCopy("Economic index", "Property values within the HOA are not increasing",
                                "When property values within an HOA are not increasing" + _HIT),
    "prop_master_assoc": MetricCopy("Master Association", "This HOA is part of a master association",
                                    "When an HOA is part of a master association" + _HIT),
    "prop_mixed_use": MetricCopy("Mixed use", "This is a mixed-use property",
                                 "When an HOA is a mixed-use property" + _HIT),
    "prop_leasehold": MetricCopy("Fee Simple/Leasehold", "The property is leasehold",
                                 "When an HOA's property is leasehold" + _HIT),
    "res_funding": MetricCopy("Reserves", "Reserves are insufficiently funded",
                              "The HOA has not been adequately funding the reserve account which has affected the score. A "
                              "remedy is to increase HOA fees so that the reserve account is fully funded. Alternatively, a "
                              "special assessment can be applied to fully fund the reserve account.",
                              "Low reserves could lead to higher HOA fees and/or a special assessment."),
    "res_study": MetricCopy("Reserve Study", "The reserve study is out of date",
                            "When an HOA's reserve study is out of date" + _HIT,
                            "An out of date reserve study can hide repair costs, which " + _HIGHER_FEES),
    "res_actual_v_plan": MetricCopy("Actual v Plan", "The HOA has not been following its budgeting plan",
                                    "When an HOA does not follow its budgeting plan" + _HIT),
    "res_special_assessment": MetricCopy("Special Assessment", "There is a current special assessment",
                                         "When an HOA has a current special assessment" + _HIT,
                                         "A current special assessment adds to what owners pay beyond their HOA fees."),
}

# Ours, not the sample's. Bob reviews these before they count as final.
REVIEW_WITH_BOB = frozenset({
    "POSITIVES.property",
    "POSITIVES.reserve",
    "PROJECTION_INTRO.decline",
    "NO_PROJECTION",
    "RATING_SPECIFICS_INTRO",
    "CATEGORY_CHART_INTRO",
    "CATEGORY_HISTORY_REASON",
    "IMPROVE_ONE",
    "IMPROVE_NONE",
    "CONCLUSION.administrative",
    "CONCLUSION.operating",
    "CONCLUSION.visual",
    "CONCLUSION.property",
    "CONCLUSION_TOP",
    "CONCLUSION_WEAKEST",
    *(f"METRIC_COPY.{key}" for key in METRIC_COPY if key not in ("prop_litigation", "res_funding")),
})
