/**
 * ============================================================
 * KrishiMitra AI
 * constants.js
 *
 * Common constants used across all Google Forms
 * ============================================================
 */

// ============================================================
// Maharashtra Districts
// ============================================================

const DISTRICTS = [
  "Ahmednagar",
  "Akola",
  "Amravati",
  "Beed",
  "Bhandara",
  "Buldhana",
  "Chandrapur",
  "Dhule",
  "Gadchiroli",
  "Gondia",
  "Hingoli",
  "Jalgaon",
  "Jalna",
  "Kolhapur",
  "Latur",
  "Mumbai City",
  "Mumbai Suburban",
  "Nagpur",
  "Nanded",
  "Nandurbar",
  "Nashik",
  "Osmanabad",
  "Palghar",
  "Parbhani",
  "Pune",
  "Raigad",
  "Ratnagiri",
  "Sangli",
  "Satara",
  "Sindhudurg",
  "Solapur",
  "Thane",
  "Wardha",
  "Washim",
  "Yavatmal"
];

// ============================================================
// Soil Types
// ============================================================

const SOIL_TYPES = [
  "काळी माती (Black Soil)",
  "लाल माती (Red Soil)",
  "गाळाची माती (Alluvial Soil)",
  "वालुकामय माती (Sandy Soil)",
  "चिकण माती (Clay Soil)",
  "लोम माती (Loamy Soil)",
  "इतर (Other)"
];

// ============================================================
// Water Sources
// ============================================================

const WATER_SOURCES = [
  "विहीर (Well)",
  "बोअरवेल (Borewell)",
  "कालवा (Canal)",
  "नदी (River)",
  "तलाव (Pond)",
  "धरण (Dam)",
  "पावसाचे पाणी (Rain Water)"
];

// ============================================================
// Irrigation Methods
// ============================================================

const IRRIGATION_TYPES = [
  "ठिबक (Drip)",
  "तुषार (Sprinkler)",
  "पूर पद्धत (Flood)",
  "पावसावर अवलंबून (Rain Fed)"
];

// ============================================================
// Farm Ownership
// ============================================================

const OWNERSHIP_TYPES = [
  "स्वतःची (Owned)",
  "भाडेतत्त्वावर (Leased)",
  "दोन्ही (Both)"
];

// ============================================================
// Education
// ============================================================

const EDUCATION_LEVELS = [
  "शिक्षण नाही",
  "प्राथमिक",
  "माध्यमिक",
  "उच्च माध्यमिक",
  "पदवी",
  "पदव्युत्तर"
];

// ============================================================
// Gender
// ============================================================

const GENDERS = [
  "पुरुष (Male)",
  "महिला (Female)",
  "इतर (Other)"
];

// ============================================================
// Farming Experience
// ============================================================

const FARMING_EXPERIENCE = [
  "१ वर्षापेक्षा कमी",
  "१ - ५ वर्षे",
  "६ - १० वर्षे",
  "११ - २० वर्षे",
  "२०+ वर्षे"
];

// ============================================================
// Major Crops
// ============================================================

const CROPS = [

  "भात (Rice)",
  "गहू (Wheat)",
  "मका (Maize)",
  "ज्वारी (Sorghum)",
  "बाजरी (Pearl Millet)",
  "कापूस (Cotton)",
  "ऊस (Sugarcane)",
  "सोयाबीन (Soybean)",
  "हरभरा (Gram)",
  "तूर (Pigeon Pea)",
  "मूग (Green Gram)",
  "उडीद (Black Gram)",
  "कांदा (Onion)",
  "बटाटा (Potato)",
  "टोमॅटो (Tomato)",
  "मिरची (Chilli)",
  "वांगी (Brinjal)",
  "द्राक्षे (Grapes)",
  "डाळिंब (Pomegranate)",
  "केळी (Banana)",
  "आंबा (Mango)",
  "संत्री (Orange)",
  "इतर (Other)"

];

// ============================================================
// Grape Varieties (Maharashtra)
// ============================================================

const GRAPE_VARIETIES = [

  "थॉमसन सीडलेस (Thompson Seedless)",
  "तास-ए-गणेश (Tas-A-Ganesh)",
  "सोनाका (Sonaka)",
  "सुपर सोनाका (Super Sonaka)",
  "माणिक चमन (Manik Chaman)",
  "शरद सीडलेस (Sharad Seedless)",
  "कृष्णा सीडलेस (Krishna Seedless)",
  "नानासाहेब पर्पल (Nanasaheb Purple)",
  "जम्बो सीडलेस (Jumbo Seedless)",
  "रेड ग्लोब (Red Globe)",
  "क्रिमसन सीडलेस (Crimson Seedless)",
  "इतर (Other)"

];

// ============================================================
// Crop Health
// ============================================================

const CROP_HEALTH = [

  "उत्कृष्ट (Excellent)",
  "चांगले (Good)",
  "मध्यम (Average)",
  "खराब (Poor)"

];

// ============================================================
// Crop Problems
// ============================================================

const CROP_PROBLEMS = [

  "पाने पिवळी पडणे (Yellow Leaves)",
  "पानांवर डाग (Leaf Spots)",
  "कीड (Pest Attack)",
  "रोग (Disease)",
  "वाढ कमी (Slow Growth)",
  "कोमेजणे (Wilting)",
  "पाणी कमी (Water Stress)",
  "पाणी जास्त (Over Irrigation)",
  "इतर (Other)"

];

// ============================================================
// Fertilizers
// ============================================================

const FERTILIZERS = [

  "युरिया (Urea)",
  "DAP",
  "MOP",
  "NPK",
  "सेंद्रिय खत (Organic Manure)",
  "कंपोस्ट",
  "शेणखत",
  "वर्मी कंपोस्ट",
  "इतर"

];

// ============================================================
// Pesticides
// ============================================================

const PESTICIDES = [

  "फंगीसाइड (Fungicide)",
  "इन्सेक्टीसाइड (Insecticide)",
  "हर्बीसाइड (Herbicide)",
  "जैविक कीटकनाशक (Bio Pesticide)",
  "नीम अर्क (Neem Extract)",
  "इतर"

];

// ============================================================
// Weather Conditions
// ============================================================

const WEATHER = [

  "Sunny",
  "Cloudy",
  "Rainy",
  "Storm",
  "Fog",
  "Windy"

];

// ============================================================
// Languages
// ============================================================

const LANGUAGES = [

  "मराठी",
  "हिंदी",
  "English"

];

// ============================================================
// Smart Farming Features
// ============================================================

const APP_FEATURES = [

  "Weather Alerts",

  "Disease Detection",

  "Irrigation Recommendation",

  "Fertilizer Recommendation",

  "Yield Prediction",

  "Market Prices",

  "Government Schemes",

  "Traditional Knowledge",

  "AI Chatbot"

];

// ============================================================
// Markets
// ============================================================

const MARKET_TYPES = [

  "APMC",

  "Local Market",

  "Trader",

  "Exporter",

  "Direct Customer",

  "Self Consumption"

];

// ============================================================
// Quality
// ============================================================

const QUALITY = [

  "Excellent",

  "Good",

  "Average",

  "Poor"

];

// ============================================================
// YES / NO
// ============================================================

const YES_NO = [

  "Yes / होय",

  "No / नाही"

];