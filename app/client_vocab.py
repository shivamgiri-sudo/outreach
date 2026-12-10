"""Words the "Find clients" rule parser knows: industries, needs (what the client needs from us), Indian places, sizes.

Plain data, no logic. Each industry has the words people type (English, Indian English and common Hinglish), the
search words a harvest sends to Google Places / OpenStreetMap, and the words matched against a lead's sector / category.
"""

# key: (label, words people type, harvest search words, words that mark a lead / prospect as this industry)
INDUSTRIES = {
    "bfsi": ("BFSI / NBFC / lending",
             ("nbfc", "nbfcs", "non banking", "non-banking", "loan", "loans", "lending", "lender", "lenders", "finance company",
              "finance companies", "microfinance", "mfi", "fintech", "fintechs", "bank", "banks", "banking", "bfsi", "credit card",
              "housing finance", "gold loan", "finance wale", "finance wali", "loan wale", "loan wali", "financial services",
              "wealth management", "stock broker", "stockbroker", "broking"),
             ("NBFC", "loan agency", "finance company"),
             ("nbfc", "loan", "lending", "finance", "financial", "fintech", "bank", "credit", "microfinance", "broking")),
    "insurance": ("Insurance", ("insurance", "insurer", "insurers", "insurance company", "insurance companies", "insurance agency",
                                "insurance broker", "insurance wale", "policy wale"),
                  ("insurance agency", "insurance company"), ("insurance", "insurer", "assurance")),
    "ecommerce": ("E-commerce / D2C", ("e-commerce", "ecommerce", "e commerce", "online store", "online stores", "d2c", "dtc",
                                       "marketplace", "online shopping", "online brand", "online brands", "online seller",
                                       "online sellers", "shopify"),
                  ("online store", "ecommerce company"), ("ecommerce", "e-commerce", "online store", "d2c", "marketplace", "online shopping")),
    "healthcare": ("Healthcare", ("hospital", "hospitals", "clinic", "clinics", "healthcare", "health care", "diagnostic",
                                  "diagnostics", "pathology", "pathlab", "path lab", "labs", "pharmacy", "pharmacies", "pharma",
                                  "doctor", "doctors", "dental", "dentist", "dentists", "nursing home", "nursing homes",
                                  "medical", "aspatal", "eye care", "ivf"),
                   ("hospital", "clinic", "diagnostic centre"),
                   ("hospital", "clinic", "health", "medical", "diagnostic", "pharma", "dental", "dentist", "doctor", "pathology", "nursing")),
    "education": ("Education", ("school", "schools", "college", "colleges", "university", "universities", "coaching",
                                "coaching centre", "coaching centres", "coaching center", "institute", "institutes", "edtech",
                                "education", "tuition", "tuitions", "academy", "academies", "training institute",
                                "coaching classes", "padhai", "playschool", "preschool"),
                  ("school", "coaching centre", "college"),
                  ("school", "college", "university", "coaching", "institute", "education", "edtech", "academy", "tuition", "training")),
    "real_estate": ("Real estate", ("real estate", "realestate", "builder", "builders", "property", "properties",
                                    "property developer", "property developers", "realty", "realtor", "realtors", "property dealer",
                                    "property dealers", "housing project", "housing projects", "flats", "plots", "proptech",
                                    "property wale"),
                    ("real estate agency", "property developer"),
                    ("real estate", "realty", "property", "properties", "builder", "construction", "housing", "realtor", "estate agent")),
    "logistics": ("Logistics", ("logistics", "courier", "couriers", "transport", "transporter", "transporters", "transport company",
                                "freight", "shipping", "cargo", "warehouse", "warehouses", "warehousing", "supply chain", "3pl",
                                "packers", "movers", "fleet", "trucking", "last mile", "transport wale"),
                  ("logistics company", "courier service", "transport company"),
                  ("logistics", "courier", "transport", "freight", "shipping", "cargo", "warehous", "supply chain", "movers", "packers")),
    "manufacturing": ("Manufacturing", ("manufacturer", "manufacturers", "manufacturing", "factory", "factories", "plant", "plants",
                                        "industrial", "fabrication", "fabricators", "msme", "msmes", "oem", "oems", "kaarkhana",
                                        "karkhana", "production unit", "garment exporters", "exporters", "exporter"),
                      ("manufacturer", "factory", "industrial company"),
                      ("manufactur", "factory", "industrial", "industries", "fabricat", "engineering", "plant", "export", "textile", "steel", "plastic")),
    "it_saas": ("IT / SaaS / software", ("software", "saas", "it company", "it companies", "it services", "it firm", "it firms",
                                         "tech company", "tech companies", "tech startup", "tech startups", "startup", "startups",
                                         "app development", "technology company", "technology companies", "software companies",
                                         "software company", "web development", "cloud", "it wale"),
                ("software company", "IT company"),
                ("software", "saas", "it services", "information technology", "technolog", "tech", "cloud", "app development", "digital")),
    "hospitality": ("Hospitality", ("hotel", "hotels", "resort", "resorts", "restaurant", "restaurants", "cafe", "cafes", "cafés",
                                    "hospitality", "banquet", "banquets", "homestay", "homestays", "hostel", "hostels", "qsr",
                                    "cloud kitchen", "cloud kitchens", "dhaba", "dhabas", "caterers", "catering"),
                    ("hotel", "restaurant", "resort"),
                    ("hotel", "resort", "restaurant", "cafe", "hospitality", "banquet", "hostel", "catering", "food")),
    "retail": ("Retail", ("retail", "retailer", "retailers", "shop", "shops", "store", "stores", "showroom", "showrooms",
                          "supermarket", "supermarkets", "kirana", "boutique", "boutiques", "mall", "malls", "dukaan", "dukan",
                          "jewellers", "jewellery", "jewelers", "electronics store", "mobile shop", "mobile shops", "furniture store"),
               ("retail store", "showroom", "supermarket"),
               ("retail", "store", "shop", "showroom", "supermarket", "mart", "boutique", "jewel", "kirana", "mall")),
    "telecom": ("Telecom / ISP", ("telecom", "telecoms", "telecommunication", "telecommunications", "isp", "isps",
                                  "internet service provider", "internet service providers", "broadband", "fiber", "fibre",
                                  "mobile operator", "dth", "cable operator", "wifi provider"),
                ("internet service provider", "telecom company", "broadband"),
                ("telecom", "internet service", "broadband", "isp", "fiber", "fibre", "network", "communications", "dth", "cable")),
    "automotive": ("Automotive dealers", ("car dealer", "car dealers", "dealership", "dealerships", "automobile", "automobiles",
                                          "automotive", "two wheeler", "two-wheeler", "bike showroom", "car showroom", "auto dealers",
                                          "ev dealer", "ev dealers"),
                   ("car dealer", "two wheeler showroom"), ("car", "motor", "auto", "automobile", "automotive", "dealer", "vehicle", "wheeler")),
    "travel": ("Travel", ("travel agency", "travel agencies", "travel agent", "travel agents", "tour operator", "tour operators",
                          "tours and travels", "travels", "holiday packages"),
               ("travel agency", "tour operator"), ("travel", "tour", "holiday")),
    "professional": ("CA / legal / consultants", ("chartered accountant", "chartered accountants", "ca firm", "ca firms", "law firm",
                                                  "law firms", "lawyer", "lawyers", "advocate", "advocates", "consultant", "consultants",
                                                  "consulting", "tax consultant", "accounting firm"),
                     ("chartered accountant", "law firm"), ("chartered", "accountant", "law", "legal", "advocate", "consult", "tax")),
    "bpo": ("BPO / call centres", ("bpo", "bpos", "kpo", "kpos", "contact centre", "contact center", "contact centres", "bpo companies",
                                   "call centre companies", "call center companies", "outsourcing companies"),
            ("BPO", "call centre"), ("bpo", "call centre", "call center", "contact centre", "contact center", "kpo", "outsourcing")),
    "staffing": ("Staffing / placement", ("staffing", "placement agency", "placement agencies", "recruitment agency",
                                          "recruitment agencies", "manpower", "manpower agency", "placement consultants", "hr consultancy"),
                 ("placement agency", "manpower agency"), ("staffing", "placement", "recruitment", "manpower", "hr consult")),
    "local": ("Small local businesses", ("salon", "salons", "spa", "spas", "gym", "gyms", "fitness", "fitness centre", "beauty parlour",
                                         "beauty parlours", "parlour", "laundry", "repair shop", "repair shops", "local business",
                                         "local businesses", "small business", "small businesses", "smb", "smbs", "chhote business",
                                         "chote business", "dukandar", "dukandaar", "plumber", "electrician", "interior designer",
                                         "interior designers", "photographer", "photographers", "pet shop", "florist"),
              ("salon", "gym", "beauty parlour"),
              ("salon", "spa", "gym", "fitness", "beauty", "parlour", "laundry", "repair", "interior", "studio", "local")),
}

# key: (label, words, angle used in an e-mail draft, contact titles worth reaching)
NEEDS = {
    "telecalling": ("Telecalling / outbound calling",
                    ("telecalling", "tele calling", "tele-calling", "telecaller", "telecallers", "outbound calling", "outbound calls",
                     "cold calling", "calling team", "call center", "call centre", "call centers", "call centres", "calling ka kaam",
                     "calling chahiye", "calling", "telesales", "tele sales", "tele-sales", "inside sales", "outbound", "voice process",
                     "lead calling"),
                    "teams that reach customers by phone", ("Sales Head", "Business Head", "Operations Head", "Founder", "Director")),
    "collections": ("Collections / recovery", ("collections", "collection agency", "collection calling", "collection ka kaam",
                                               "collection chahiye", "debt recovery", "loan recovery", "vasooli", "vasuli",
                                               "emi reminder", "emi reminders", "overdue payments"),
                    "lenders that chase overdue payments", ("Collections Head", "Credit Manager", "Operations Head", "Founder")),
    "customer_support": ("Customer support", ("customer support", "customer care", "helpdesk", "help desk", "inbound support",
                                              "customer service", "chat support", "email support", "support team", "inbound calls",
                                              "inbound", "complaint handling"),
                         "teams that handle customer queries", ("Customer Service Head", "CX Head", "Operations Head", "Founder")),
    "lead_generation": ("Lead generation", ("lead generation", "lead gen", "leadgen", "appointment setting", "demand generation",
                                            "more customers", "more leads", "new customers", "grahak", "leads chahiye", "enquiries chahiye",
                                            "more enquiries", "enquiries"),
                        "businesses that want more enquiries", ("Marketing Head", "Sales Head", "Founder", "Director")),
    "hiring": ("Hiring / recruitment", ("hiring", "recruitment", "recruiting", "recruit", "hire", "staff chahiye", "bharti chahiye",
                                        "open roles", "open positions", "job openings", "jobs", "vacancies", "vacancy", "hiring kar rahe"),
               "teams that are hiring", ("HR Head", "Talent Acquisition Head", "HR Manager", "Founder")),
    "back_office": ("Back office / data work", ("back office", "backoffice", "data entry", "kyc", "verification", "document processing",
                                                "data processing", "non voice", "non-voice"),
                    "teams with document and data work", ("Operations Head", "Founder", "Director")),
    "digital_marketing": ("Digital marketing", ("digital marketing", "seo", "social media", "performance marketing", "google ads",
                                                "meta ads", "facebook ads", "instagram marketing", "online marketing"),
                          "businesses that market online", ("Marketing Head", "Founder", "Director")),
}
DEFAULT_TITLES = ("Founder", "Director", "CEO", "Owner", "Business Head")

CITIES = (
    "Agra", "Ahmedabad", "Ajmer", "Aligarh", "Amritsar", "Aurangabad", "Bareilly", "Belgaum", "Bengaluru", "Bhopal", "Bhubaneswar",
    "Bikaner", "Chandigarh", "Chennai", "Coimbatore", "Cuttack", "Dehradun", "Delhi", "Dhanbad", "Durgapur", "Erode", "Faridabad",
    "Ghaziabad", "Goa", "Gorakhpur", "Greater Noida", "Gurugram", "Guwahati", "Gwalior", "Howrah", "Hubli", "Hyderabad", "Indore",
    "Jabalpur", "Jaipur", "Jalandhar", "Jammu", "Jamshedpur", "Jodhpur", "Kanpur", "Kochi", "Kolhapur", "Kolkata", "Kota",
    "Kozhikode", "Lucknow", "Ludhiana", "Madurai", "Mangaluru", "Meerut", "Mohali", "Moradabad", "Mumbai", "Mysuru", "Nagpur",
    "Nashik", "Navi Mumbai", "Noida", "Panipat", "Patna", "Puducherry", "Pune", "Raipur", "Rajkot", "Ranchi", "Salem", "Siliguri",
    "Solapur", "Sonipat", "Srinagar", "Surat", "Thane", "Thiruvananthapuram", "Tiruchirappalli", "Tiruppur", "Udaipur", "Vadodara",
    "Varanasi", "Vijayawada", "Visakhapatnam", "Warangal", "Zirakpur",
)
CITY_ALIASES = {
    "bangalore": "Bengaluru", "blr": "Bengaluru", "gurgaon": "Gurugram", "ggn": "Gurugram", "bombay": "Mumbai", "madras": "Chennai",
    "calcutta": "Kolkata", "new delhi": "Delhi", "dilli": "Delhi", "noida extension": "Greater Noida", "vizag": "Visakhapatnam",
    "trivandrum": "Thiruvananthapuram", "cochin": "Kochi", "mysore": "Mysuru", "mangalore": "Mangaluru", "baroda": "Vadodara",
    "pondicherry": "Puducherry", "trichy": "Tiruchirappalli", "calicut": "Kozhikode", "benaras": "Varanasi", "banaras": "Varanasi",
    "poona": "Pune", "hyd": "Hyderabad", "secunderabad": "Hyderabad", "amdavad": "Ahmedabad", "kanpur nagar": "Kanpur",
}
REGIONS = {
    "ncr": ("Delhi", "Noida", "Gurugram", "Ghaziabad", "Faridabad"), "delhi ncr": ("Delhi", "Noida", "Gurugram", "Ghaziabad", "Faridabad"),
    "mmr": ("Mumbai", "Thane", "Navi Mumbai"), "tricity": ("Chandigarh", "Mohali", "Zirakpur"),
}
STATES = (
    "Andhra Pradesh", "Assam", "Bihar", "Chhattisgarh", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
    "Madhya Pradesh", "Maharashtra", "Odisha", "Punjab", "Rajasthan", "Tamil Nadu", "Telangana", "Uttar Pradesh", "Uttarakhand",
    "West Bengal",
)
STATE_ALIASES = {"up": "Uttar Pradesh", "mp": "Madhya Pradesh", "tn": "Tamil Nadu", "wb": "West Bengal", "orissa": "Odisha"}
COUNTRY_WORDS = ("pan india", "pan-india", "all india", "across india", "whole india", "poore india", "india")

SIZE_WORDS = {
    "small": (None, 50), "chhoti": (None, 50), "choti": (None, 50), "chhote": (None, 50), "chote": (None, 50), "startup": (None, 50),
    "startups": (None, 50), "mid-size": (51, 500), "mid size": (51, 500), "midsize": (51, 500), "medium": (51, 500),
    "mid-sized": (51, 500), "sme": (11, 250), "smes": (11, 250), "large": (500, None), "big": (500, None), "badi": (500, None),
    "bade": (500, None), "enterprise": (1000, None), "enterprises": (1000, None),
}

STOPWORDS = frozenset("""
a an the and or of in at on near around to from for with by that which who whom whose is are was were be been being this
these those it its into than then them they their our we us you your i me my mine find show list get give need needs want wants
looking look search some any all every company companies business businesses firm firms org orgs organisation organisations
organization organizations people clients client customers customer prospects prospect leads lead please kindly like such
ke ki ka ko se mein me main hai hain ho aur ya jo jinko jinke jisko jinhe chahiye chaiye wale wali wala walon liye koi kuch sab
bhi par pe tak hum humein mujhe hamein dhundo dhoondo batao do karo kar karna karte karti apne apna apni unko unke unki inko
based located serving operating working doing do does doing who've have has had can could would should will also only just more
many most new good best top nahi nahin kaam chhod chhodke mat waale waali type types kind sort
""".split())
EXCLUDE_WORDS = ("not", "except", "excluding", "exclude", "without", "no", "bina", "other than", "minus", "avoid")
REQUIRE_EMAIL_WORDS = ("with email", "with emails", "email id", "with e-mail", "email address", "emails ke saath", "email wale")
REQUIRE_PHONE_WORDS = ("with phone", "with phones", "phone number", "phone numbers", "with mobile", "mobile number", "contact number",
                       "number ke saath", "phone wale")
