/**
 * ============================================================
 * KrishiMitra AI
 * FarmerQuestions.js
 *
 * Farmer Registration Form (short core version, Dec 2026).
 *
 * Grape farmers only, and kept short (about 3 minutes on a phone):
 * who and where the farmer is, the vineyard, alert language and
 * consent. The longer research questions (profile, technology use,
 * traditional knowledge, IoT interest, photos, ...) were dropped;
 * their farmers/farms columns stay in the schema, empty.
 * ============================================================
 */

const FARMER_QUESTIONS = [

    // ==========================================================
    // SECTION 1
    // Farmer
    // ==========================================================

    {
        type: "section",
        title: "👨‍🌾 शेतकरी माहिती | Farmer"
    },

    {
        type: "text",
        field: "farmer_name",
        title: "शेतकऱ्याचे पूर्ण नाव\n(Farmer Full Name)",
        required: true
    },

    {
        type: "phone",
        field: "mobile_number",
        title: "मोबाईल क्रमांक\n(Mobile Number)",
        required: true
    },

    // Alerts go to this number, else to mobile_number.
    {
        type: "phone",
        field: "whatsapp_number",
        title: "व्हॉट्सअॅप क्रमांक (वेगळा असल्यास)\n(WhatsApp Number, if different)",
        required: false
    },

    // ==========================================================
    // SECTION 2
    // Location
    // ==========================================================

    {
        type: "section",
        title: "📍 ठिकाण | Location"
    },

    {
        type: "text",
        field: "village",
        title: "गाव\n(Village)",
        required: true
    },

    {
        type: "text",
        field: "taluka",
        title: "तालुका\n(Taluka)",
        required: true
    },

    {
        type: "dropdown",
        field: "district",
        title: "जिल्हा\n(District)",
        options: DISTRICTS,
        required: true
    },

    // Exact weather for the vineyard. Ingest reads "lat, long" numbers or a
    // full Maps URL; short maps.app.goo.gl share links can't be read.
    {
        type: "paragraph",
        field: "gps_location",
        title: "द्राक्ष बागेचे लोकेशन (ऐच्छिक)\n(Vineyard location, optional)",
        helpText: "Google Maps मध्ये बागेवर बोट दाबून ठेवा आणि वर दिसणारे अंक (उदा. 20.0059, 73.7897) येथे पेस्ट करा. / " +
                  "In Google Maps, long-press your vineyard and paste the numbers shown at the top (e.g. 20.0059, 73.7897).",
        required: false
    },

    // ==========================================================
    // SECTION 3
    // Vineyard
    // ==========================================================

    {
        type: "section",
        title: "🍇 द्राक्ष बाग | Vineyard"
    },

    {
        type: "number",
        field: "farm_area",
        title: "द्राक्ष बागेचे क्षेत्र (एकरमध्ये)\n(Vineyard Area in Acres)",
        required: true
    },

    {
        type: "dropdown",
        field: "crop_variety",
        title: "द्राक्षाची मुख्य जात\n(Main Grape Variety)",
        options: GRAPE_VARIETIES,
        required: true
    },

    {
        type: "dropdown",
        field: "irrigation",
        title: "सिंचन पद्धत\n(Irrigation Method)",
        options: IRRIGATION_TYPES,
        required: true
    },

    {
        type: "checkbox",
        field: "soil_type",
        title: "मातीचा प्रकार\n(Soil Type)",
        options: SOIL_TYPES,
        required: false
    },

    {
        type: "paragraph",
        field: "major_crop_problem",
        title: "द्राक्ष शेतीतील मुख्य समस्या (ऐच्छिक)\n(Main Problem in Grape Farming, optional)",
        required: false
    },

    // ==========================================================
    // SECTION 4
    // Alerts & consent
    // ==========================================================

    {
        type: "section",
        title: "🔔 इशारे व संमती | Alerts & Consent"
    },

    {
        type: "checkbox",
        field: "languages",
        title: "पसंतीची भाषा\n(Preferred Language)",
        options: LANGUAGES,
        required: true
    },

    {
        type: "yesno",
        field: "consent",
        title: "मी दिलेली माहिती संशोधन, AI मॉडेल विकसित करणे आणि KrishiMitra AI सुधारण्यासाठी वापरण्यास संमती देतो.\n(I agree to allow my data to be used for research and improving KrishiMitra AI.)",
        required: true
    }

];
