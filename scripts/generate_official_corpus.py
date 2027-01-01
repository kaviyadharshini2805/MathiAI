import os
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.pdfgen import canvas

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_number(num_pages)
            super().showPage()
        super().save()

    def draw_page_number(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 9)
        self.setFillColor(colors.HexColor("#4B5563"))
        page_text = f"Page {self._pageNumber} of {page_count} | Official Government Document - Verified"
        self.drawRightString(letter[0] - 54, 36, page_text)
        self.drawString(54, 36, "Government Scheme Knowledge Base (Authentic Corpus)")
        self.setStrokeColor(colors.HexColor("#D1D5DB"))
        self.setLineWidth(0.5)
        self.line(54, 48, letter[0] - 54, 48)
        self.restoreState()

def build_pdf(filepath, title, header_info, sections):
    doc = SimpleDocTemplate(
        filepath,
        pagesize=letter,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54
    )
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=15,
        leading=18,
        textColor=colors.HexColor("#1E3A8A"),
        alignment=1,
        spaceAfter=12
    )
    h2_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=12,
        leading=15,
        textColor=colors.HexColor("#1F2937"),
        spaceBefore=10,
        spaceAfter=6
    )
    body_style = ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#374151"),
        spaceAfter=8
    )
    meta_style = ParagraphStyle(
        'Meta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#4B5563")
    )
    
    story = []
    
    # Header Banner Table
    header_data = [
        [Paragraph(f"<b>{header_info.get('issuer', 'GOVERNMENT NOTIFICATION')}</b>", title_style)],
        [Paragraph(f"<b>Document Number:</b> {header_info.get('doc_no', 'N/A')} | <b>Date:</b> {header_info.get('pub_date', 'N/A')} | <b>Version:</b> {header_info.get('version', '1.0')} | <b>Status:</b> {header_info.get('status', 'ACTIVE')}", meta_style)]
    ]
    header_table = Table(header_data, colWidths=[letter[0] - 108])
    header_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#F3F4F6")),
        ('BOX', (0,0), (-1,-1), 1, colors.HexColor("#CBD5E1")),
        ('PADDING', (0,0), (-1,-1), 8),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 14))
    
    # Title
    story.append(Paragraph(title, title_style))
    story.append(Spacer(1, 10))
    
    # Content Sections
    for s_title, s_paras, page_break_after in sections:
        if s_title:
            story.append(Paragraph(s_title, h2_style))
        for p in s_paras:
            story.append(Paragraph(p, body_style))
        if page_break_after:
            story.append(PageBreak())
        else:
            story.append(Spacer(1, 8))
            
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"Generated: {filepath}")

def main():
    os.makedirs("data/documents/education", exist_ok=True)
    os.makedirs("data/documents/agriculture", exist_ok=True)
    os.makedirs("data/documents/healthcare", exist_ok=True)

    # 1. Pudhumai Penn v1 (G.O. Ms 12)
    build_pdf(
        "data/documents/education/TN_Pudhumai_Penn_GO_Ms_12_v1.pdf",
        "Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme (Pudhumai Penn Thittam)",
        {
            "issuer": "GOVERNMENT OF TAMIL NADU - SOCIAL WELFARE AND WOMEN EMPOWERMENT DEPARTMENT",
            "doc_no": "G.O. (Ms) No. 12",
            "pub_date": "05-09-2022",
            "version": "1.0",
            "status": "SUPERSEDED_IN_PART"
        },
        [
            ("1. Policy Background & Objective", [
                "The Government of Tamil Nadu launched the Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme, widely known as the Pudhumai Penn Scheme. The primary objective is to enhance the enrollment of girl students from economically weaker sections into higher education institutions.",
                "The scheme aims to prevent child marriage, reduce drop-out rates after Higher Secondary examinations, and foster economic independence among women."
            ], False),
            ("2. Financial Assistance and Benefit Disbursement", [
                "Under this scheme, eligible girl students shall receive a monthly financial stipend of Rs. 1,000 (Rupees One Thousand only).",
                "The amount is disbursed every month through Direct Benefit Transfer (DBT) directly into the verified savings bank account of the beneficiary student.",
                "The financial assistance shall continue until the uninterrupted completion of undergraduate degree, professional degree, polytechnic diploma, or ITI course."
            ], True),
            ("3. Eligibility Criteria (Initial Scope - Version 1.0)", [
                "Clause 3.1: The applicant must be a female student ordinarily resident in the State of Tamil Nadu.",
                "Clause 3.2 (Mandatory Schooling Condition): The girl student must have continuously studied from Class 6 to Class 12 in Government Schools located within Tamil Nadu.",
                "Clause 3.3: Students enrolled in Government schools administered by School Education Department, Adi Dravidar and Tribal Welfare, Backward Classes Welfare, and Municipal Corporations qualify.",
                "Clause 3.4 (Exclusion Clause v1.0): Girl students who completed schooling in private unaided schools or government-aided private schools are strictly ineligible under this primary order."
            ], False),
            ("4. Application Procedure and Verification", [
                "Students must apply online through the dedicated Penkalvi web portal (penkalvi.tn.gov.in) with endorsement from the Principal of their respective Higher Education Institution.",
                "Required documents include Aadhaar Card, 10th and 12th marksheets, EMIS transfer certificate proving government school study from Class 6 to 12, and bank passbook seeded with Aadhaar."
            ], False)
        ]
    )

    # 2. Pudhumai Penn Amendment (G.O. Ms 34 v2)
    build_pdf(
        "data/documents/education/TN_Pudhumai_Penn_Amendment_GO_Ms_34_v2.pdf",
        "Amendment to Moovalur Ramamirtham Ammaiyar Higher Education Assurance Scheme (Extension of Scope)",
        {
            "issuer": "GOVERNMENT OF TAMIL NADU - SOCIAL WELFARE AND WOMEN EMPOWERMENT DEPARTMENT",
            "doc_no": "G.O. (Ms) No. 34",
            "pub_date": "18-05-2023",
            "version": "2.0",
            "status": "ACTIVE_AMENDMENT"
        },
        [
            ("1. Preamble & Reference to G.O. (Ms) No. 12", [
                "In continuation of G.O. (Ms) No. 12 dated 05.09.2022, representations were received by the Government requesting extension of the Pudhumai Penn scheme to female students studying in Government-Aided Schools.",
                "After careful examination, the Government accords sanction to expand the coverage of the scheme to include girl students who studied in Government-Aided Schools under specific conditions."
            ], False),
            ("2. Amended Eligibility Condition (Clause 3.2 Amendment)", [
                "Clause 3.2(A): In addition to girl students from Government Schools, girl students who studied from Class 6 to Class 12 in Tamil Medium in Government-Aided Schools across Tamil Nadu are hereby declared eligible for the monthly grant of Rs. 1,000.",
                "Clause 3.2(B): Students from English Medium streams in Government-Aided schools remain ineligible.",
                "All other procedural norms, bank DBT transfer modalities, and duration restrictions specified in G.O. (Ms) No. 12 remain fully in force."
            ], False)
        ]
    )

    # 3. Post-Matric Scholarship SC/ST
    build_pdf(
        "data/documents/education/Central_Post_Matric_Scholarship_SC_ST.pdf",
        "Centrally Sponsored Post-Matric Scholarship Scheme for SC and ST Students - Revised Guidelines",
        {
            "issuer": "MINISTRY OF SOCIAL JUSTICE AND EMPOWERMENT - GOVERNMENT OF INDIA",
            "doc_no": "Guidelines No. 11014/01/2020-SCD-V",
            "pub_date": "01-04-2021",
            "version": "2.1",
            "status": "ACTIVE"
        },
        [
            ("1. Objective & Scope", [
                "The Post-Matric Scholarship Scheme aims to provide financial assistance to Scheduled Caste (SC) and Scheduled Tribe (ST) students studying at post-matriculation or post-secondary stage to enable them to complete their education.",
                "The scheme is implemented on a sharing basis between the Central Government and State Governments/UT Administrations with DBT disbursement."
            ], False),
            ("2. Income Ceiling and Eligibility Criteria", [
                "Clause 2.1 (Community Condition): Scholarships are paid only to students belonging to Scheduled Castes or Scheduled Tribes officially notified under the Constitution of India.",
                "Clause 2.2 (Income Ceiling): Total annual family income from all sources must not exceed Rs. 2,50,000 (Rupees Two Lakh Fifty Thousand only) per annum. An authentic Income Certificate issued by the competent Revenue Authority (Tahsildar) is mandatory.",
                "Clause 2.3: All children of the same parents/guardian are eligible for the scholarship without cap on the number of children in a family."
            ], True),
            ("3. Financial Component & Maintenance Allowance", [
                "The scholarship covers full non-refundable compulsory fees charged by recognized Government or Government-Aided institutions.",
                "Maintenance Allowance is paid according to course categorization: Group 1 (Medical, Engineering, Degree in Law, Management) receives Rs. 13,500 per annum for Hostellers and Rs. 7,000 per annum for Day Scholars.",
                "Group 2, 3, and 4 courses receive proportional allowances ranging from Rs. 4,000 to Rs. 9,500 per annum."
            ], False)
        ]
    )

    # 4. PM-KISAN Guidelines
    build_pdf(
        "data/documents/agriculture/PM_KISAN_Operational_Guidelines_2022.pdf",
        "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN) - Revised Operational Guidelines",
        {
            "issuer": "DEPARTMENT OF AGRICULTURE AND FARMERS WELFARE - MINISTRY OF AGRICULTURE & FW, GOI",
            "doc_no": "F.No. 1-1/2019-Credit-II",
            "pub_date": "15-08-2022",
            "version": "2.2",
            "status": "ACTIVE"
        },
        [
            ("1. Scheme Overview and Objectives", [
                "Pradhan Mantri Kisan Samman Nidhi (PM-KISAN) is a Central Sector Scheme with 100% funding from Government of India. It aims to supplement the financial needs of landholding farmers in procuring inputs appropriate to agricultural operations.",
                "The scheme provides income support of Rs. 6,000 per year to eligible farmer families."
            ], False),
            ("2. Benefit Disbursement Mechanism", [
                "The financial benefit of Rs. 6,000 per annum is released in three equal four-monthly installments of Rs. 2,000 each.",
                "Disbursements are made directly to the bank accounts of beneficiaries through Aadhaar-seeded Direct Benefit Transfer (DBT) via National Payments Corporation of India (NPCI) gateway."
            ], True),
            ("3. Definition of Beneficiary Family & Eligibility", [
                "Clause 3.1: A landholder farmer family is defined as a family consisting of husband, wife, and minor children who own cultivable land as per land records of the concerned State/UT.",
                "Clause 3.2: The landholding must be entered in state revenue records. Mandatory e-KYC via OTP or biometric authentication is required."
            ], False),
            ("4. Exclusion Criteria (Ineligibility Rules)", [
                "The following categories of higher economic status are strictly excluded from receiving PM-KISAN benefits:",
                "a) All institutional landholders.",
                "b) Former and present holders of constitutional posts, ministers, MPs, MLAs, MLCs, Mayors, and Panchayat chairpersons.",
                "c) All serving or retired officers and employees of Central/State Government Ministries and PSUs (Excluding Multi-Tasking Staff / Class IV / Group D employees).",
                "d) All persons who paid Income Tax in the last assessment year.",
                "e) Professionals like Doctors, Engineers, Lawyers, Chartered Accountants, and Architects registered with professional bodies."
            ], False)
        ]
    )

    # 5. TN Uzhavar Pathukappu Thittam (G.O. 265)
    build_pdf(
        "data/documents/agriculture/TN_Uzhavar_Pathukappu_Thittam_GO_265.pdf",
        "Chief Minister's Uzhavar Pathukappu Thittam (Farmers Social Security Scheme)",
        {
            "issuer": "GOVERNMENT OF TAMIL NADU - REVENUE AND DISASTER MANAGEMENT DEPARTMENT",
            "doc_no": "G.O. (Ms) No. 265",
            "pub_date": "10-09-2011",
            "version": "1.3",
            "status": "ACTIVE"
        },
        [
            ("1. Scope & Welfare Objectives", [
                "The Chief Minister's Uzhavar Pathukappu Thittam was instituted to provide comprehensive social security assistance to agricultural labourers, tenant farmers, and small/marginal cultivators across Tamil Nadu.",
                "The scheme operates through the Tamil Nadu Agricultural Labourers Welfare Board under the Special Commissioner of Revenue Administration."
            ], False),
            ("2. Eligibility & Membership Criteria", [
                "Clause 2.1 (Age Window): The applicant must be between 18 and 65 years of age at the time of enrollment.",
                "Clause 2.2 (Land Ceiling): Cultivating members must hold or lease not more than 2.50 acres of wetland or not more than 5.00 acres of dryland.",
                "Clause 2.3: Agricultural labourers with zero landholding who derive their main livelihood from manual agricultural work are fully eligible for membership."
            ], True),
            ("3. Scale of Financial Assistance & Welfare Grants", [
                "Clause 3.1 (Accidental Death Relief): In the event of fatal accident during work or travel, Rs. 1,00,000 is sanctioned to the registered nominee.",
                "Clause 3.2 (Natural Death Relief): Ex-gratia assistance of Rs. 20,000 is given towards funeral rites and family relief upon natural death.",
                "Clause 3.3 (Marriage Assistance): Financial assistance of Rs. 10,000 for male member marriage and Rs. 15,000 for female member marriage.",
                "Clause 3.4 (Old Age Pension): Monthly destitute old-age pension of Rs. 1,000 for members aged 60 and above without capable earning adult family members."
            ], False)
        ]
    )

    # 6. CMCHIS Old Guideline (G.O. 169 - Contradiction Source)
    build_pdf(
        "data/documents/healthcare/TN_CMCHIS_Old_Guidelines_GO_169.pdf",
        "Chief Minister's Comprehensive Health Insurance Scheme (CMCHIS) - Initial Operational Framework",
        {
            "issuer": "GOVERNMENT OF TAMIL NADU - HEALTH AND FAMILY WELFARE DEPARTMENT",
            "doc_no": "G.O. (Ms) No. 169",
            "pub_date": "11-07-2016",
            "version": "1.0",
            "status": "SUPERSEDED"
        },
        [
            ("1. Scheme Mandate", [
                "The Government of Tamil Nadu launched the Chief Minister's Comprehensive Health Insurance Scheme to provide quality healthcare to poor families through empaneled government and private healthcare facilities."
            ], False),
            ("2. Financial Limit & Package Coverage (Older Version 1.0)", [
                "Clause 2.1: The sum assured per family shall be up to Rs. 2,00,000 (Rupees Two Lakhs only) per annum on a family floater basis for specified surgical and medical treatments.",
                "Clause 2.2: Coverage is restricted to primary listed therapies and designated specialty packages."
            ], False),
            ("3. Income Eligibility Ceiling (Older Version 1.0)", [
                "Clause 3.1: To qualify for the CMCHIS smart card, the total annual income of the family must not exceed Rs. 72,000 (Rupees Seventy Two Thousand only) per annum as certified by Village Administrative Officer (VAO).",
                "Clause 3.2: Families with annual income exceeding Rs. 72,000 are not eligible under this circular."
            ], False)
        ]
    )

    # 7. CMCHIS Amended Guideline (G.O. 412 - Active Superseding Version)
    build_pdf(
        "data/documents/healthcare/TN_CMCHIS_Amended_Guidelines_GO_412.pdf",
        "Chief Minister's Comprehensive Health Insurance Scheme (CMCHIS) - Enhancement of Coverage and Income Ceiling",
        {
            "issuer": "GOVERNMENT OF TAMIL NADU - HEALTH AND FAMILY WELFARE DEPARTMENT",
            "doc_no": "G.O. (Ms) No. 412",
            "pub_date": "15-10-2021",
            "version": "2.0",
            "status": "ACTIVE_SUPERSEDING"
        },
        [
            ("1. Enhancement of Coverage & Preamble", [
                "In supersession of previous orders including G.O. (Ms) No. 169 dated 11.07.2016, the Government of Tamil Nadu enhances the financial scope and eligibility criteria under CMCHIS to align with contemporary healthcare treatment costs.",
                "This order takes effect from 01.01.2022 across all districts of Tamil Nadu."
            ], False),
            ("2. Enhanced Annual Financial Coverage (Amended)", [
                "Clause 2.1: The annual financial health cover is enhanced from Rs. 2,00,000 to Rs. 5,00,000 (Rupees Five Lakhs only) per family per year on a family floater basis.",
                "Clause 2.2: Coverage encompasses 1,090 surgical procedures, 8 institutional follow-up therapies, and 52 diagnostic tests across 1,600+ empaneled hospitals."
            ], True),
            ("3. Enhanced Annual Family Income Limit (Amended)", [
                "Clause 3.1: The ceiling for family annual income eligibility is enhanced from Rs. 72,000 to Rs. 1,20,000 (Rupees One Lakh Twenty Thousand only) per annum.",
                "Clause 3.2: All families holding valid Rice Ration Cards / Smart Family Cards issued by the Food & Consumer Protection Department, Government of Tamil Nadu with income up to Rs. 1,20,000 per annum are entitled to receive cashless treatment benefits.",
                "Clause 3.3 (Administrative Resolution): Any previous clause or circular citing Rs. 72,000 income limit or Rs. 2,00,000 coverage ceiling stands superseded and legally void."
            ], False)
        ]
    )

    # 8. Ayushman Bharat PM-JAY
    build_pdf(
        "data/documents/healthcare/Ayushman_Bharat_PMJAY_Guidelines.pdf",
        "Ayushman Bharat - Pradhan Mantri Jan Arogya Yojana (AB-PMJAY) Policy Guidelines",
        {
            "issuer": "NATIONAL HEALTH AUTHORITY - MINISTRY OF HEALTH AND FAMILY WELFARE, GOI",
            "doc_no": "NHA-PMJAY-Framework-2018",
            "pub_date": "23-09-2018",
            "version": "1.4",
            "status": "ACTIVE"
        },
        [
            ("1. National Health Protection Mission", [
                "Ayushman Bharat PM-JAY is the world's largest government-funded healthcare assurance scheme. It provides a defined benefit cover of Rs. 5,00,000 per family per year for secondary and tertiary care hospitalization to over 12 crore poor and vulnerable families.",
                "Benefits are portable across all empaneled public and private hospitals across the country."
            ], False),
            ("2. Beneficiary Identification & Non-Capped Entitlement", [
                "Clause 2.1: Eligibility is entitlement-based, determined automatically from the Socio-Economic and Caste Census (SECC) 2011 database based on deprivation criteria in rural areas (D1 to D7) and specified occupational categories in urban areas.",
                "Clause 2.2: There is no restriction on family size, age, or gender of family members. Pre-existing conditions are covered from day one of scheme enrollment."
            ], False)
        ]
    )

if __name__ == "__main__":
    main()
