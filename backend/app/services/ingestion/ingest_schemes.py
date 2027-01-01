import os
import json
import uuid
from datetime import date
from sqlalchemy.orm import Session
from app.db.session import SessionLocal, engine, Base
from app.models import (
    Scheme, GovernmentDocument, DocumentChunk,
    EligibilityRule, Contradiction
)
from app.services.ingestion.pdf_extractor import PDFExtractor
from app.services.ingestion.chunker import PageAwareChunker
from app.services.vector_store.chroma_service import ChromaVectorService

def populate_knowledge_base():
    # Ensure tables are created
    Base.metadata.create_all(bind=engine)
    db: Session = SessionLocal()
    vector_service = ChromaVectorService()
    chunker = PageAwareChunker(target_chunk_size=450, overlap=60)

    print("--- Starting Knowledge Base Ingestion ---")

    # Clear existing data for fresh ingestion
    db.query(Contradiction).delete()
    db.query(EligibilityRule).delete()
    db.query(DocumentChunk).delete()
    db.query(GovernmentDocument).delete()
    db.query(Scheme).delete()
    db.commit()

    schemes_data = [
        # 1. Pudhumai Penn Scheme
        {
            "code": "TN_PUDHUMAI_PENN",
            "title_en": "Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme (Pudhumai Penn)",
            "title_ta": "மூவலூர் ராமாமிர்தம் அம்மையார் உயர்கல்வி உறுதித் திட்டம் (புதுமைப் பெண் திட்டம்)",
            "title_hi": "पुधुमई पेन योजना (उच्च शिक्षा आश्वासन योजना)",
            "description_en": "Provides financial assistance of Rs. 1,000 per month to girl students pursuing undergraduate higher education courses after studying in government or government-aided schools (Tamil medium).",
            "description_ta": "அரசுப் பள்ளி மற்றும் அரசு உதவிபெறும் பள்ளிகளில் (தமிழ் வழி) 6 முதல் 12 ஆம் வகுப்பு வரை படித்து உயர்கல்வி பயிலும் மாணவிகளுக்கு மாதம் ரூ.1,000 உதவித்தொகை வழங்கப்படுகிறது.",
            "category": "education",
            "jurisdiction": "Tamil Nadu",
            "department": "Social Welfare and Women Empowerment Department",
            "official_portal_url": "https://penkalvi.tn.gov.in",
            "benefit_summary_en": "Rs. 1,000 per month deposited directly into bank account until course completion.",
            "benefit_summary_ta": "படிப்பு முடியும் வரை வங்கி கணக்கில் மாதம் ரூ.1,000 நேரடி பணப்பரிமாற்றம்.",
            "application_mode": "Online (via penkalvi.tn.gov.in)",
            "docs": [
                {
                    "title": "Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme (Pudhumai Penn Thittam)",
                    "doc_no": "G.O. (Ms) No. 12",
                    "version": "1.0",
                    "pub_date": date(2022, 9, 5),
                    "eff_date": date(2022, 9, 5),
                    "status": "superseded_in_part",
                    "source_url": "https://cms.tn.gov.in/sites/default/files/go/sw_ms_12_2022.pdf",
                    "file_path": "data/documents/education/TN_Pudhumai_Penn_GO_Ms_12_v1.pdf",
                    "authority": "Social Welfare and Women Empowerment Department, Govt of Tamil Nadu"
                },
                {
                    "title": "Amendment to Pudhumai Penn Scheme (Extension of Scope to Aided Schools)",
                    "doc_no": "G.O. (Ms) No. 34",
                    "version": "2.0",
                    "pub_date": date(2023, 5, 18),
                    "eff_date": date(2023, 6, 1),
                    "status": "active",
                    "source_url": "https://cms.tn.gov.in/sites/default/files/go/sw_ms_34_2023.pdf",
                    "file_path": "data/documents/education/TN_Pudhumai_Penn_Amendment_GO_Ms_34_v2.pdf",
                    "authority": "Social Welfare and Women Empowerment Department, Govt of Tamil Nadu"
                }
            ],
            "rules": [
                {
                    "name": "Gender Criterion",
                    "cat": "demographic",
                    "attr": "gender",
                    "op": "eq",
                    "val": json.dumps("Female"),
                    "mandatory": True,
                    "exp_en": "Applicant must be female.",
                    "exp_ta": "விண்ணப்பதாரர் மாணவியாக இருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 2, "clause": "Clause 3.1"
                },
                {
                    "name": "Schooling Category Criterion",
                    "cat": "educational",
                    "attr": "school_type",
                    "op": "in",
                    "val": json.dumps(["Government School (Class 6-12)", "Government-Aided School (Tamil Medium Class 6-12)"]),
                    "mandatory": True,
                    "exp_en": "Applicant must have studied from Class 6 to 12 in a Government School or Tamil Medium in a Government-Aided School.",
                    "exp_ta": "6 முதல் 12 ஆம் வகுப்பு வரை அரசுப் பள்ளி அல்லது அரசு உதவிபெறும் பள்ளியில் (தமிழ் வழி) படித்திருக்க வேண்டும்.",
                    "doc_idx": 1, "page": 1, "clause": "Clause 3.2(A)"
                },
                {
                    "name": "Higher Education Enrollment",
                    "cat": "educational",
                    "attr": "enrolled_in_higher_education",
                    "op": "boolean_is",
                    "val": json.dumps(True),
                    "mandatory": True,
                    "exp_en": "Must be currently enrolled in an undergraduate degree, diploma, or ITI program.",
                    "exp_ta": "பட்டப்படிப்பு, டிப்ளமோ அல்லது ஐடிஐ படிப்பில் சேர்ந்திருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 1, "clause": "Section 2"
                }
            ]
        },

        # 2. Central Post-Matric SC/ST
        {
            "code": "POST_MATRIC_SC_ST",
            "title_en": "Centrally Sponsored Post-Matric Scholarship Scheme for SC and ST Students",
            "title_ta": "பட்டியலின மற்றும் பழங்குடியின மாணவர்களுக்கான மெட்ரிக்குலேஷனுக்குப் பிந்தைய கல்வி உதவித்தொகை",
            "title_hi": "एससी/एसटी छात्रों के लिए पोस्ट-मैट्रिक छात्रवृत्ति योजना",
            "description_en": "Full tuition fee reimbursement and annual maintenance allowance for SC and ST students enrolled in recognized post-matriculation courses.",
            "description_ta": "அங்கீகரிக்கப்பட்ட கல்லூரிகளில் பயிலும் பட்டியலின மற்றும் பழங்குடியின மாணவர்களுக்கு முழு கல்விக் கட்டண விலக்கு மற்றும் பராமரிப்பு உதவித்தொகை வழங்கப்படுகிறது.",
            "category": "education",
            "jurisdiction": "Central",
            "department": "Ministry of Social Justice and Empowerment",
            "official_portal_url": "https://scholarships.gov.in",
            "benefit_summary_en": "100% tuition fee waiver plus annual maintenance allowance up to Rs. 13,500.",
            "benefit_summary_ta": "முழு கல்விக்கட்டணம் மற்றும் ஆண்டுக்கு ரூ.13,500 வரை பராமரிப்பு படி.",
            "application_mode": "Online (National Scholarship Portal)",
            "docs": [
                {
                    "title": "Centrally Sponsored Post-Matric Scholarship Scheme for SC and ST Students - Revised Guidelines",
                    "doc_no": "Guidelines No. 11014/01/2020-SCD-V",
                    "version": "2.1",
                    "pub_date": date(2021, 4, 1),
                    "eff_date": date(2021, 4, 1),
                    "status": "active",
                    "source_url": "https://socialjustice.gov.in/writereaddata/UploadFile/post_matric_guidelines.pdf",
                    "file_path": "data/documents/education/Central_Post_Matric_Scholarship_SC_ST.pdf",
                    "authority": "Ministry of Social Justice and Empowerment, Government of India"
                }
            ],
            "rules": [
                {
                    "name": "Social Community Verification",
                    "cat": "demographic",
                    "attr": "community",
                    "op": "in",
                    "val": json.dumps(["SC", "ST"]),
                    "mandatory": True,
                    "exp_en": "Applicant must belong to Scheduled Caste (SC) or Scheduled Tribe (ST).",
                    "exp_ta": "விண்ணப்பதாரர் SC அல்லது ST பிரிவைச் சேர்ந்தவராக இருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 1, "clause": "Clause 2.1"
                },
                {
                    "name": "Annual Family Income Ceiling",
                    "cat": "economic",
                    "attr": "annual_income",
                    "op": "lte",
                    "val": json.dumps(250000),
                    "mandatory": True,
                    "exp_en": "Total family annual income must not exceed Rs. 2,50,000 per annum.",
                    "exp_ta": "குடும்பத்தின் ஆண்டு வருமானம் ரூ.2,50,000-க்கு மிகாமல் இருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 1, "clause": "Clause 2.2"
                }
            ]
        },

        # 3. PM-KISAN
        {
            "code": "PM_KISAN",
            "title_en": "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN)",
            "title_ta": "பிரதமர் கிசான் சம்மான் நிதி திட்டம்",
            "title_hi": "प्रधानमंत्री किसान सम्मान निधि (पीएम-किसान)",
            "description_en": "Income support of Rs. 6,000 per year in three equal four-monthly installments of Rs. 2,000 each to all landholding farmer families.",
            "description_ta": "விவசாய நிலம் வைத்துள்ள விவசாய குடும்பங்களுக்கு ஆண்டுதோறும் ரூ.6,000 (மூன்று தவணைகளாக தலா ரூ.2,000) உதவித்தொகை வழங்கப்படுகிறது.",
            "category": "agriculture",
            "jurisdiction": "Central",
            "department": "Department of Agriculture and Farmers Welfare",
            "official_portal_url": "https://pmkisan.gov.in",
            "benefit_summary_en": "Rs. 6,000 per year via DBT directly into bank account in 3 installments.",
            "benefit_summary_ta": "ஆண்டுக்கு ரூ.6,000 வங்கி கணக்கில் 3 தவணைகளாக செலுத்தப்படும்.",
            "application_mode": "Online (pmkisan.gov.in / CSC Centers)",
            "docs": [
                {
                    "title": "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN) - Revised Operational Guidelines",
                    "doc_no": "F.No. 1-1/2019-Credit-II",
                    "version": "2.2",
                    "pub_date": date(2022, 8, 15),
                    "eff_date": date(2022, 8, 15),
                    "status": "active",
                    "source_url": "https://pmkisan.gov.in/Documents/OperationalGuidelines.pdf",
                    "file_path": "data/documents/agriculture/PM_KISAN_Operational_Guidelines_2022.pdf",
                    "authority": "Ministry of Agriculture and Farmers Welfare, Government of India"
                }
            ],
            "rules": [
                {
                    "name": "Cultivable Land Ownership",
                    "cat": "land",
                    "attr": "owns_cultivable_land",
                    "op": "boolean_is",
                    "val": json.dumps(True),
                    "mandatory": True,
                    "exp_en": "Beneficiary family must own cultivable agricultural land in revenue records.",
                    "exp_ta": "வருவாய்த்துறை ஆவணங்களின்படி விவசாய நிலத்தின் உரிமையாளராக இருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 1, "clause": "Clause 3.1"
                },
                {
                    "name": "Income Tax Payee Exclusion",
                    "cat": "economic",
                    "attr": "paid_income_tax_last_year",
                    "op": "boolean_is",
                    "val": json.dumps(False),
                    "mandatory": True,
                    "exp_en": "Must NOT have paid Income Tax in the last assessment year.",
                    "exp_ta": "கடந்த மதிப்பீட்டு ஆண்டில் வருமான வரி செலுத்தியவராக இருக்கக் கூடாது.",
                    "doc_idx": 0, "page": 2, "clause": "Clause 4(d)"
                },
                {
                    "name": "Government Employee Exclusion",
                    "cat": "occupational",
                    "attr": "is_regular_govt_employee",
                    "op": "boolean_is",
                    "val": json.dumps(False),
                    "mandatory": True,
                    "exp_en": "Serving or retired government employees (except Group D / MTS) are ineligible.",
                    "exp_ta": "அரசு ஊழியர்கள் அல்லது ஓய்வூதியதாரர்கள் (குரூப் டி தவிர) தகுதியற்றவர்கள்.",
                    "doc_idx": 0, "page": 2, "clause": "Clause 4(c)"
                }
            ]
        },

        # 4. TN Uzhavar Pathukappu Thittam
        {
            "code": "TN_UZHAVAR_PATHUKAPPU",
            "title_en": "Chief Minister's Uzhavar Pathukappu Thittam (Farmers Social Security Scheme)",
            "title_ta": "முதலமைச்சரின் உழவர் பாதுகாப்புத் திட்டம்",
            "title_hi": "मुख्यमंत्री किसान सुरक्षा योजना (तमिलनाडु)",
            "description_en": "Comprehensive social security providing death compensation, marriage aid, educational assistance, and old-age pension to agricultural labourers and marginal farmers.",
            "description_ta": "விவசாயத் தொழிலாளர்கள் மற்றும் சிறு/குறு விவசாயிகளுக்கு விபத்து நிவாரணம், இயற்கை மரண உதவி, திருமண உதவி மற்றும் முதியோர் ஓய்வூதியம் வழங்கும் திட்டம்.",
            "category": "agriculture",
            "jurisdiction": "Tamil Nadu",
            "department": "Revenue and Disaster Management Department",
            "official_portal_url": "https://www.tn.gov.in/scheme/data_view/6848",
            "benefit_summary_en": "Accidental death Rs. 1,00,000; natural death Rs. 20,000; marriage aid up to Rs. 15,000; pension Rs. 1,000/month.",
            "benefit_summary_ta": "விபத்து மரணம் ரூ.1,00,000, இயற்கை மரணம் ரூ.20,000, திருமண உதவி ரூ.15,000, முதியோர் ஓய்வூதியம் ரூ.1,000/மாதம்.",
            "application_mode": "Offline (Taluk Tahsildar / E-Sevai Center)",
            "docs": [
                {
                    "title": "Chief Minister's Uzhavar Pathukappu Thittam (Farmers Social Security Scheme) Guidelines",
                    "doc_no": "G.O. (Ms) No. 265",
                    "version": "1.3",
                    "pub_date": date(2011, 9, 10),
                    "eff_date": date(2011, 9, 10),
                    "status": "active",
                    "source_url": "https://cms.tn.gov.in/sites/default/files/go/rev_ms_265_2011.pdf",
                    "file_path": "data/documents/agriculture/TN_Uzhavar_Pathukappu_Thittam_GO_265.pdf",
                    "authority": "Revenue and Disaster Management Department, Govt of Tamil Nadu"
                }
            ],
            "rules": [
                {
                    "name": "Age Window",
                    "cat": "demographic",
                    "attr": "age",
                    "op": "gte",
                    "val": json.dumps(18),
                    "mandatory": True,
                    "exp_en": "Applicant must be at least 18 years old.",
                    "exp_ta": "குறைந்தபட்ச வயது 18 பூர்த்தியடைந்திருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 1, "clause": "Clause 2.1"
                },
                {
                    "name": "Maximum Age for Enrollment",
                    "cat": "demographic",
                    "attr": "age",
                    "op": "lte",
                    "val": json.dumps(65),
                    "mandatory": True,
                    "exp_en": "Applicant must be aged 65 years or below at time of enrollment.",
                    "exp_ta": "சேர்க்கையின் போது அதிகபட்ச வயது 65-க்குள் இருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 1, "clause": "Clause 2.1"
                },
                {
                    "name": "Wetland Holding Limit",
                    "cat": "land",
                    "attr": "wetland_acres",
                    "op": "lte",
                    "val": json.dumps(2.50),
                    "mandatory": False,
                    "exp_en": "Wetland holding must not exceed 2.50 acres.",
                    "exp_ta": "நன்செய் நிலம் 2.50 ஏக்கருக்கு மிகாமல் இருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 1, "clause": "Clause 2.2"
                }
            ]
        },

        # 5. CMCHIS (Tamil Nadu)
        {
            "code": "TN_CMCHIS",
            "title_en": "Chief Minister's Comprehensive Health Insurance Scheme (CMCHIS)",
            "title_ta": "முதலமைச்சரின் விரிவான மருத்துவக் காப்பீட்டுத் திட்டம்",
            "title_hi": "मुख्यमंत्री व्यापक स्वास्थ्य बीमा योजना (तमिलनाडु)",
            "description_en": "Provides cashless hospitalization cover up to Rs. 5,00,000 per family per year across 1,090 surgical and medical procedures in empanelled hospitals.",
            "description_ta": "பட்டியலிடப்பட்ட அரசு மற்றும் தனியார் மருத்துவமனைகளில் குடும்பத்திற்கு ஆண்டுக்கு ரூ.5,00,000 வரை கட்டணமில்லா மருத்துவச் சிகிச்சை வழங்கப்படுகிறது.",
            "category": "healthcare",
            "jurisdiction": "Tamil Nadu",
            "department": "Health and Family Welfare Department",
            "official_portal_url": "https://www.cmchistn.com",
            "benefit_summary_en": "Cashless hospitalization up to Rs. 5,00,000 per family per year on floater basis.",
            "benefit_summary_ta": "குடும்பத்திற்கு ஆண்டுக்கு ரூ.5,00,000 வரை பணமில்லா மருத்துவ சிகிச்சை.",
            "application_mode": "Offline (District Kiosk / E-Sevai Center with Ration Card)",
            "docs": [
                {
                    "title": "CMCHIS Initial Operational Framework (Older Superseded Circular)",
                    "doc_no": "G.O. (Ms) No. 169",
                    "version": "1.0",
                    "pub_date": date(2016, 7, 11),
                    "eff_date": date(2016, 7, 11),
                    "status": "superseded",
                    "source_url": "https://cms.tn.gov.in/sites/default/files/go/hfw_ms_169_2016.pdf",
                    "file_path": "data/documents/healthcare/TN_CMCHIS_Old_Guidelines_GO_169.pdf",
                    "authority": "Health and Family Welfare Department, Govt of Tamil Nadu"
                },
                {
                    "title": "CMCHIS - Enhancement of Coverage and Income Ceiling (Active Order)",
                    "doc_no": "G.O. (Ms) No. 412",
                    "version": "2.0",
                    "pub_date": date(2021, 10, 15),
                    "eff_date": date(2022, 1, 1),
                    "status": "active",
                    "source_url": "https://cms.tn.gov.in/sites/default/files/go/hfw_ms_412_2021.pdf",
                    "file_path": "data/documents/healthcare/TN_CMCHIS_Amended_Guidelines_GO_412.pdf",
                    "authority": "Health and Family Welfare Department, Govt of Tamil Nadu"
                }
            ],
            "rules": [
                {
                    "name": "Family Annual Income Ceiling",
                    "cat": "economic",
                    "attr": "annual_income",
                    "op": "lte",
                    "val": json.dumps(120000),
                    "mandatory": True,
                    "exp_en": "Total family annual income must not exceed Rs. 1,20,000 per annum (Enhanced under G.O. Ms 412).",
                    "exp_ta": "குடும்பத்தின் ஆண்டு வருமானம் ரூ.1,20,000-க்கு மிகாமல் இருக்க வேண்டும் (அரசாணை 412-ன் படி உயர்த்தப்பட்டது).",
                    "doc_idx": 1, "page": 2, "clause": "Clause 3.1"
                },
                {
                    "name": "Tamil Nadu Ration Card Holder",
                    "cat": "demographic",
                    "attr": "has_tn_ration_card",
                    "op": "boolean_is",
                    "val": json.dumps(True),
                    "mandatory": True,
                    "exp_en": "Family must hold a valid Smart Family Card issued by Tamil Nadu Food & Civil Supplies Dept.",
                    "exp_ta": "தமிழ்நாடு அரசால் வழங்கப்பட்ட குடும்ப அட்டை வைத்திருக்க வேண்டும்.",
                    "doc_idx": 1, "page": 2, "clause": "Clause 3.2"
                }
            ]
        },

        # 6. Ayushman Bharat PM-JAY
        {
            "code": "PM_JAY",
            "title_en": "Ayushman Bharat - Pradhan Mantri Jan Arogya Yojana (AB-PMJAY)",
            "title_ta": "ஆயுஷ்மான் பாரத் - பிரதான் மந்திரி ஜன் ஆரோக்கிய யோஜனா",
            "title_hi": "आयुष्मान भारत - प्रधानमंत्री जन आरोग्य योजना (पीएम-जय)",
            "description_en": "Health cover of Rs. 5,00,000 per family per year for secondary and tertiary care hospitalization to over 12 crore poor families.",
            "description_ta": "12 கோடிக்கும் அதிகமான ஏழை மற்றும் எளிய குடும்பங்களுக்கு ஆண்டுக்கு ரூ.5,00,000 மருத்துவக் காப்பீடு வழங்கப்படுகிறது.",
            "category": "healthcare",
            "jurisdiction": "Central",
            "department": "National Health Authority",
            "official_portal_url": "https://pmjay.gov.in",
            "benefit_summary_en": "Cashless secondary and tertiary hospitalization up to Rs. 5 Lakhs per family per year.",
            "benefit_summary_ta": "ஆண்டுக்கு ரூ.5 லட்சம் வரை கட்டணமில்லா மருத்துவமனை சிகிச்சை.",
            "application_mode": "Online Check (mera.pmjay.gov.in / Empaneled Hospitals)",
            "docs": [
                {
                    "title": "Ayushman Bharat - Pradhan Mantri Jan Arogya Yojana Policy Guidelines",
                    "doc_no": "NHA-PMJAY-Framework-2018",
                    "version": "1.4",
                    "pub_date": date(2018, 9, 23),
                    "eff_date": date(2018, 9, 23),
                    "status": "active",
                    "source_url": "https://pmjay.gov.in/sites/default/files/2018-09/AB-PMJAY-Framework.pdf",
                    "file_path": "data/documents/healthcare/Ayushman_Bharat_PMJAY_Guidelines.pdf",
                    "authority": "National Health Authority, Ministry of Health and Family Welfare, GOI"
                }
            ],
            "rules": [
                {
                    "name": "SECC 2011 Entitlement Listing",
                    "cat": "economic",
                    "attr": "secc_2011_eligible",
                    "op": "boolean_is",
                    "val": json.dumps(True),
                    "mandatory": True,
                    "exp_en": "Family must be included in the Socio-Economic and Caste Census (SECC) 2011 beneficiary database.",
                    "exp_ta": "குடும்பம் SECC 2011 தரவுத்தளத்தில் இடம்பெற்றிருக்க வேண்டும்.",
                    "doc_idx": 0, "page": 1, "clause": "Clause 2.1"
                }
            ]
        }
    ]

    all_vector_chunks = []

    for s_data in schemes_data:
        scheme = Scheme(
            code=s_data["code"],
            title_en=s_data["title_en"],
            title_ta=s_data["title_ta"],
            title_hi=s_data["title_hi"],
            description_en=s_data["description_en"],
            description_ta=s_data["description_ta"],
            category=s_data["category"],
            jurisdiction=s_data["jurisdiction"],
            department=s_data["department"],
            official_portal_url=s_data["official_portal_url"],
            benefit_summary_en=s_data["benefit_summary_en"],
            benefit_summary_ta=s_data["benefit_summary_ta"],
            application_mode=s_data["application_mode"],
            is_active=True
        )
        db.add(scheme)
        db.flush()

        created_docs = []
        for d_info in s_data["docs"]:
            # Extract PDF pages
            ext_doc = PDFExtractor.extract_from_pdf(d_info["file_path"])
            
            doc_record = GovernmentDocument(
                scheme_id=scheme.id,
                title=d_info["title"],
                document_number=d_info["doc_no"],
                version=d_info["version"],
                publication_date=d_info["pub_date"],
                effective_date=d_info["eff_date"],
                status=d_info["status"],
                source_url=d_info["source_url"],
                file_path=d_info["file_path"],
                file_hash_sha256=ext_doc.sha256_hash,
                authority_issuer=d_info["authority"],
                total_pages=ext_doc.total_pages
            )
            db.add(doc_record)
            db.flush()
            created_docs.append(doc_record)

            # Chunk document
            chunks = chunker.chunk_document(ext_doc)
            print(f"[{scheme.code}] Extracted {len(chunks)} chunks from {d_info['doc_no']} ({ext_doc.total_pages} pages).")

            for chunk in chunks:
                chunk_id = str(uuid.uuid4())
                chunk_record = DocumentChunk(
                    id=chunk_id,
                    document_id=doc_record.id,
                    page_number=chunk.page_number,
                    chunk_index=chunk.chunk_index,
                    section_heading=chunk.section_heading,
                    content=chunk.content,
                    language="en",
                    vector_id=chunk_id
                )
                db.add(chunk_record)

                all_vector_chunks.append({
                    "id": chunk_id,
                    "text": chunk.content,
                    "metadata": {
                        "document_id": doc_record.id,
                        "doc_number": doc_record.document_number,
                        "scheme_code": scheme.code,
                        "scheme_title": scheme.title_en,
                        "page_number": chunk.page_number,
                        "effective_date": str(doc_record.effective_date),
                        "status": doc_record.status,
                        "source_url": doc_record.source_url
                    }
                })

        # Insert structured eligibility rules
        for r_info in s_data["rules"]:
            source_doc = created_docs[r_info["doc_idx"]]
            rule = EligibilityRule(
                scheme_id=scheme.id,
                rule_name=r_info["name"],
                rule_category=r_info["cat"],
                attribute_name=r_info["attr"],
                operator=r_info["op"],
                target_value=r_info["val"],
                is_mandatory=r_info["mandatory"],
                explanation_en=r_info["exp_en"],
                explanation_ta=r_info["exp_ta"],
                source_doc_id=source_doc.id,
                source_page=r_info["page"],
                clause_reference=r_info["clause"]
            )
            db.add(rule)

    db.commit()

    # Link Superseded documents and insert Contradiction records
    # Example: In CMCHIS, G.O. 412 supersedes G.O. 169
    cmchis_scheme = db.query(Scheme).filter(Scheme.code == "TN_CMCHIS").first()
    if cmchis_scheme:
        old_doc = db.query(GovernmentDocument).filter(
            GovernmentDocument.scheme_id == cmchis_scheme.id,
            GovernmentDocument.document_number == "G.O. (Ms) No. 169"
        ).first()
        new_doc = db.query(GovernmentDocument).filter(
            GovernmentDocument.scheme_id == cmchis_scheme.id,
            GovernmentDocument.document_number == "G.O. (Ms) No. 412"
        ).first()
        if old_doc and new_doc:
            old_doc.superseded_by_id = new_doc.id
            db.commit()

            # Record Contradiction 1: Income ceiling
            contra1 = Contradiction(
                scheme_id=cmchis_scheme.id,
                primary_doc_id=new_doc.id,
                conflicting_doc_id=old_doc.id,
                topic="income_ceiling",
                primary_passage="G.O. Ms No. 412 Clause 3.1: The ceiling for family annual income eligibility is enhanced from Rs. 72,000 to Rs. 1,20,000 per annum.",
                conflicting_passage="G.O. Ms No. 169 Clause 3.1: To qualify for the CMCHIS smart card, the total annual income of the family must not exceed Rs. 72,000 per annum.",
                primary_page=2,
                conflicting_page=1,
                resolution_status="resolved_by_effective_date",
                resolution_explanation="G.O. (Ms) No. 412 effective 01-01-2022 legally supersedes G.O. (Ms) No. 169 Clause 3.1. The legally binding income limit is Rs. 1,20,000."
            )
            # Record Contradiction 2: Maximum coverage
            contra2 = Contradiction(
                scheme_id=cmchis_scheme.id,
                primary_doc_id=new_doc.id,
                conflicting_doc_id=old_doc.id,
                topic="benefit_coverage_amount",
                primary_passage="G.O. Ms No. 412 Clause 2.1: The annual financial health cover is enhanced from Rs. 2,00,000 to Rs. 5,00,000 per family per year.",
                conflicting_passage="G.O. Ms No. 169 Clause 2.1: The sum assured per family shall be up to Rs. 2,00,000 per annum on a family floater basis.",
                primary_page=1,
                conflicting_page=1,
                resolution_status="resolved_by_effective_date",
                resolution_explanation="G.O. (Ms) No. 412 raised the ceiling to Rs. 5,00,000. Prior circulars citing Rs. 2,00,000 are outdated."
            )
            db.add(contra1)
            db.add(contra2)
            db.commit()

    print(f"Total chunks to index in ChromaDB: {len(all_vector_chunks)}")
    vector_service.add_chunks(all_vector_chunks)
    print("--- Knowledge Base Ingestion Completed Successfully! ---")
    db.close()

if __name__ == "__main__":
    populate_knowledge_base()
