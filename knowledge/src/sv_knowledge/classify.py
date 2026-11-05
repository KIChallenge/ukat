"""Tier, insurer and region classification for the SozDok legal corpus.

Nothing is deleted: every law is indexed; the tier only decides whether it is
searched by default (core), on request (context) or only with scope=all
(specialist). Every decision carries a reason and is written to
var/law-tiers.tsv for review.
"""

from __future__ import annotations

import re

# Laws whose content directly concerns insured persons' benefits, procedures
# and exemptions (use-case areas A–F).
CORE_LAWS: dict[str, str] = {
    "ASVG": "benefit law (ÖGK/PVA/AUVA insured)",
    "GSVG": "benefit law (SVS, trade)",
    "BSVG": "benefit law (SVS, farmers)",
    "B-KUVG": "benefit law (BVAEB)",
    "FSVG": "benefit law (freelancers)",
    "APG": "pension law",
    "AlVG": "unemployment benefits",
    "BPGG": "Pflegegeld",
    "BPGGEinstV_1999": "Pflegegeld assessment",
    "BPGGKinderEinstV": "Pflegegeld assessment for children",
    "RPGG_2012": "Pflegegeld guidelines",
    "FLAG": "family allowance",
    "KBGG": "childcare allowance",
    "MuKiPassV_2002": "Mutter-Kind-/Eltern-Kind-Pass",
    "Satzung_OEGK_2025": "current ÖGK statute",
    "KrankenO_OEGK_2025": "current ÖGK health care rules",
    "SVS-Satzung_2024": "current SVS statute",
    "SVS-KrankenO_2024": "current SVS health care rules",
    "Satzung_BVAEB_2026": "current BVAEB statute",
    "KrankenO_BVAEB_2026": "current BVAEB health care rules",
    "Satzung_AUVA_2025": "current AUVA statute",
    "Satzung_PVA_2020": "PVA statute",
    "RRK_2021": "rehabilitation / Kur guidelines",
    "RRZ_2008": "prescription fee exemption",
    "RBZRehab_2005": "exemption from reha co-payments",
    "RBS_2005": "service fee (e-card) exemption",
    "RVU": "preventive check-up",
    "RJU_2016": "youth check-up",
    "RFG_2020": "ÖGK health-strengthening measures",
    "RUF_2020": "support fund grants",
    "RGFP": "health promotion and prevention",
    "Ausnahmen_von_der_Einhebung_des_Behandlungsbeitrages-Ambulanz": "outpatient fee exemptions",
    "Einheitliche_Vorgaben_DVSV_Startbonus": "Startbonus",
    "ListeAMK": "non-reimbursable medicine categories",
    "Heilmittel-Bewilligungs-_und_KontrollV": "medicine approval procedure",
    "veraendW_ASVG_GSVG_BSVG_B-KUVG_BPGG_2026": "current-year values (thresholds, fees)",
    "veraendW_ASVG,_GSVG,_BSVG,_B-KUVG,_BPGG_2026": "current-year values (thresholds, fees)",
    "Aufwertung_und_Anpassung_nach_ASVG,_GSVG,_BSVG,_B-KUVG,_BPGG_fuer_2026": "current-year values",
    "EFZG": "continued pay during sick leave",
    "RBZGesVors_2011": "exemption from co-payments for health-strengthening stays",
    "Richtlinie_des_BMSG_zu_§_21a_BPGG": "support grants for caring relatives",
    "Auszahlung_des_Angehoerigenbonus_durch_den_zustaendigen_Entscheidungstraeger": "Angehörigenbonus",
    "Versorgungsplan_Kieferorthopaedie-Hauptbehandlung": "orthodontic treatment for children",
}

# Explicit context placements that the document-type rules would otherwise
# send to specialist.
CONTEXT_LAWS: dict[str, str] = {
    "Rehabilitationsplan_(Stammfassung)": "rehabilitation facility planning",
    "OEGK_Aerzte-GV": "ÖGK contract with physicians (services)",
    "Uebersicht_Rechtsgrundlagen_Richtlinien": "overview of legal bases",
}

# Superseded predecessors of current statutes/health care rules: kept, but
# only searched with scope=all.
_SUPERSEDED = re.compile(
    r"^(KrankenO_GKK_|KrankenO_VAEB_|KrankenO_BVA_|KrankenO_BVAEB_2020$|Satzung_GKK_|Satzung_VAEB_|"
    r"Satzung_SVGW_|Satzung_AUVA_2020$|RRK_2005$|SV-SR_2021$|RBGKV_2010$|OESG-VO_2020$|RLV$|"
    r"Satzung_GKK_Oberoesterreich|veraendW_(?!ASVG_GSVG_BSVG_B-KUVG_BPGG_2026$|ASVG,_GSVG,_BSVG,_B-KUVG,_BPGG_2026$)|"
    r"AufTeilSchlV_|IESGZuschlagAlVG_|FamValVO_202[345]$|Preisband|KBGG_AufwErsV_|BPGGEinbezV_|"
    r"UEbergangsbestimmungen|KUG$|KGG$)"
)

# Internal administration of the insurers (staff, governance, accounting,
# statistics, IT security) and amending acts.
_INTERNAL = re.compile(
    r"^(DO\.|PO[-_]|PO$|GO[-_]|GO$|GOHV|GOKDV|MGO|AnhGO|.*_Anh_GO|Erlassung_einer_MGO|statWeis|RechnVorschr|"
    r"RDPP|RLGA|RFA$|RLPK|RLVPK|RGB$|RCM_|RZIR_|RFSZ_|RRGeb_|RStrukt|RLV_2016|SV-SR_|RMDFUE_|RMH_|RBV$|"
    r"REDV_|RZR_|RGZ_|RZusArb_|RERS_|RAGH_|RBA$|RGS$|RGaeD|RKZS|RKKVM_|RPD$|REV$|RBF_|RZB_|RBUEP_|RPI_|"
    r"Satzung_DVSV|SV-DSV|Arbeitstext_SV-DSV|AbrGr_|Nov_BGBl|TrinkPausch|Aufloesung_der_|V_Zusammenfuehrung_GKK|"
    r"BKK|.*Kommission|RechtsberKommV|SV-NeuerlassungskommV|Rechtsber_2005|Bericht_der_Rechtsbereinigungskommission|"
    r"Kostenverguetung|Hoehe_der_Kostenverguetung|VerguetungEinhebung|Festsetzung_der_Betraege|TEST$|"
    r"Entwicklung_Kompetenz_DV|Uebersicht_GO_LSA|GesamtvertragsK|Vergleich_SV_Gesetze|Parallelgesetzgebung|"
    r"KaisBot|Satzung_PI_Linz|Satzung_VANotariat|NVG_2020|BUAG|SchwerarbeitsKommissionsV|Lohnstufenschema|"
    r"Datenuebermittlung|Durchfuehrung_der_UEbermittlung|Meldung_Praesenzdienst|AMS_AnweisV|Einhebungsverordnung|"
    r"BeitrEinhV|BeitrStrafgV|BestaetStrafgV|FOnV_2002|AmtSigFundstK|BaustellendatenbankV|PDStV|e-card_Foto)"
)

_SPECIALIST_DOC_TYPES = {
    "SVAbk", "DO", "GO", "AnhGO", "MusterR", "PO", "Weisung", "Abrechnungsregeln",
    "DSV", "IntR", "sonst DVSV", "sonst HV", "Handbuch", "PauschBetr", "VK-V",
}

_CONTEXT_DOC_TYPES = {
    "BG", "V", "VO", "K", "V Eur", "E Eur", "Empfehlung HV", "Empfehlung HV ", "Feststellung",
    "RL DVSV", "Satzung", "KrankenO", "sonstiges", "OSG Verordnung", "BVG",
    "Veröffentlichungen Arzneimittelwesen",
}


def tier_for(law_id: str, doc_type: str | None) -> tuple[str, str]:
    if law_id in CORE_LAWS:
        return "core", CORE_LAWS[law_id]
    if law_id in CONTEXT_LAWS:
        return "context", CONTEXT_LAWS[law_id]
    if law_id.startswith("AbkSozSi_"):
        return "specialist", "bilateral/multilateral social security agreement"
    if _SUPERSEDED.match(law_id):
        return "specialist", "superseded or historical version"
    if _INTERNAL.match(law_id):
        return "specialist", "internal administration / amending act"
    if doc_type in _SPECIALIST_DOC_TYPES:
        return "specialist", f"document type {doc_type}"
    if doc_type in _CONTEXT_DOC_TYPES:
        return "context", f"document type {doc_type}"
    return "context", f"default (document type {doc_type or 'unknown'})"


_SVS = re.compile(r"^(GSVG|BSVG|FSVG|SVSG|SVS-|IntegrRL_SVS|IntegrRL_SVBauern|SVA_)")
_BVAEB = re.compile(r"(^B-KUVG|BVAEB|^KrankenO_BVA_|VAEB|EUB-SVG)")
_OEGK = re.compile(r"(OEGK|GKK)")


def insurers_for(law_id: str) -> list[str]:
    """Health insurer(s) a text is specific to; [] = applies to every insurer."""
    if _SVS.search(law_id):
        return ["svs"]
    if _BVAEB.search(law_id):
        return ["bvaeb"]
    if _OEGK.search(law_id):
        return ["oegk"]
    return []


_REGIONS: list[tuple[str, re.Pattern[str]]] = [
    ("wien", re.compile(r"(_W$|Wien)")),
    ("niederoesterreich", re.compile(r"(NOE|Niederoesterreich)")),
    ("oberoesterreich", re.compile(r"(OOE|Oberoesterreich|_Linz)")),
    ("salzburg", re.compile(r"(Sbg|Salzburg)")),
    ("tirol", re.compile(r"Tirol")),
    ("vorarlberg", re.compile(r"(Vbg|Vorarlberg)")),
    ("kaernten", re.compile(r"(Ktn|Kaernten)")),
    ("steiermark", re.compile(r"(Stmk|Steiermark|stmkGKK)")),
    ("burgenland", re.compile(r"(Bgld|Burgenland)")),
]


def region_for(law_id: str) -> str:
    for region, pattern in _REGIONS:
        if pattern.search(law_id):
            return region
    return "at"
