-- Seed lookup tables with the EXACT option strings the Google Forms use
-- (google_forms/constants.js DISTRICTS / CROPS), so ingested responses
-- satisfy the foreign keys without translation.

INSERT INTO ref_districts (district_name) VALUES
    ('Ahmednagar'), ('Akola'), ('Amravati'), ('Beed'), ('Bhandara'), ('Buldhana'),
    ('Chandrapur'), ('Dhule'), ('Gadchiroli'), ('Gondia'), ('Hingoli'), ('Jalgaon'),
    ('Jalna'), ('Kolhapur'), ('Latur'), ('Mumbai City'), ('Mumbai Suburban'),
    ('Nagpur'), ('Nanded'), ('Nandurbar'), ('Nashik'), ('Osmanabad'), ('Palghar'),
    ('Parbhani'), ('Pune'), ('Raigad'), ('Ratnagiri'), ('Sangli'), ('Satara'),
    ('Sindhudurg'), ('Solapur'), ('Thane'), ('Wardha'), ('Washim'), ('Yavatmal')
ON CONFLICT DO NOTHING;

INSERT INTO ref_crops (crop_name) VALUES
    ('भात (Rice)'), ('गहू (Wheat)'), ('मका (Maize)'), ('ज्वारी (Sorghum)'),
    ('बाजरी (Pearl Millet)'), ('कापूस (Cotton)'), ('ऊस (Sugarcane)'),
    ('सोयाबीन (Soybean)'), ('हरभरा (Gram)'), ('तूर (Pigeon Pea)'),
    ('मूग (Green Gram)'), ('उडीद (Black Gram)'), ('कांदा (Onion)'),
    ('बटाटा (Potato)'), ('टोमॅटो (Tomato)'), ('मिरची (Chilli)'), ('वांगी (Brinjal)'),
    ('द्राक्षे (Grapes)'), ('डाळिंब (Pomegranate)'), ('केळी (Banana)'),
    ('आंबा (Mango)'), ('संत्री (Orange)'), ('इतर (Other)')
ON CONFLICT DO NOTHING;
