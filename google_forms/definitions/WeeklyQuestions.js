/**
 * ============================================================
 * KrishiMitra AI
 * WeeklyQuestions.js
 *
 * Weekly Vineyard Observation Form (short core version, Dec 2026).
 *
 * Kept short on purpose (about 2 minutes on a phone) so farmers
 * fill it every week. It asks what the risk engine and the later
 * disease models need: pruning date, growth stage, diseases/pests
 * seen, sprays and rain. Other weekly_observations columns stay in
 * the schema and are simply left empty.
 *
 * crop_stage options match "form_crop_stage" in
 * risk_engine/krishimitra_risk/data/phenology.json; disease_name
 * options use the engine's disease names (trigger_matrix.json).
 * ============================================================
 */

const WEEKLY_QUESTIONS = [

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
        title: "शेतकऱ्याचे नाव\n(Farmer Name)",
        required: true
    },

    // Join key for ingest: farmers can't know their Farmer ID.
    {
        type: "phone",
        field: "mobile_number",
        title: "नोंदणीच्या वेळी दिलेला मोबाईल क्रमांक\n(Mobile Number used at registration)",
        required: true
    },

    {
        type: "date",
        field: "observation_date",
        title: "निरीक्षणाची तारीख\n(Observation Date)",
        required: true
    },

    // ==========================================================
    // SECTION 2
    // Vineyard status
    // ==========================================================

    {
        type: "section",
        title: "🍇 बागेची स्थिती | Vineyard Status"
    },

    {
        type: "date",
        field: "last_pruning_date",
        title: "शेवटची छाटणी कधी केली? (अंदाजे तारीख चालेल)\n(Date of the last pruning, approximate is fine)",
        required: true
    },

    {
        type: "multipleChoice",
        field: "last_pruning_type",
        title: "ती कोणती छाटणी होती?\n(Which pruning was it?)",
        options: [
            "फळ छाटणी (Forward / fruit pruning)",
            "खरड छाटणी (Back / foundation pruning)"
        ],
        required: true
    },

    {
        type: "dropdown",
        field: "crop_stage",
        title: "बागेची सध्याची अवस्था\n(Current Growth Stage)",
        options: [
            "डोळे फुटणे (Budbreak)",
            "फूट वाढ (Shoot growth)",
            "फुलोरा (Flowering)",
            "मणी वाढ (Berry set & development)",
            "पक्वता (Veraison & ripening)",
            "काढणीस तयार (Harvest ready)"
        ],
        required: true
    },

    {
        type: "dropdown",
        field: "crop_health",
        title: "बागेची एकूण स्थिती\n(Overall Vineyard Health)",
        options: CROP_HEALTH,
        required: true
    },

    // ==========================================================
    // SECTION 3
    // Disease & pests
    // ==========================================================

    {
        type: "section",
        title: "🦠 रोग व कीड | Disease & Pests"
    },

    {
        type: "yesno",
        field: "disease_found",
        title: "या आठवड्यात रोग आढळला का?\n(Was any disease seen this week?)",
        required: true
    },

    {
        type: "dropdown",
        field: "disease_name",
        title: "मुख्य रोग कोणता?\n(Main disease seen)",
        options: [
            "केवडा (Downy Mildew)",
            "भुरी (Powdery Mildew)",
            "करपा (Anthracnose)",
            "घडकुज (Botrytis Bunch Rot)",
            "जिवाणूजन्य ठिपके (Bacterial Leaf Spot)",
            "इतर / माहित नाही (Other / not sure)"
        ],
        required: false
    },

    {
        type: "dropdown",
        field: "disease_severity",
        title: "रोगाची तीव्रता\n(Disease Severity)",
        options: [
            "कमी (Low)",
            "मध्यम (Medium)",
            "जास्त (High)",
            "गंभीर (Critical)"
        ],
        required: false
    },

    {
        type: "drive",
        field: "disease_photo",
        title: "रोगाचा फोटो (ऐच्छिक)\n(Disease photo, optional)"
    },

    {
        type: "yesno",
        field: "pest_found",
        title: "कीड आढळली का?\n(Were pests seen?)",
        required: true
    },

    {
        type: "text",
        field: "pest_name",
        title: "कीडीचे नाव\n(Name of Pest)",
        required: false
    },

    // ==========================================================
    // SECTION 4
    // Sprays, rain & irrigation
    // ==========================================================

    {
        type: "section",
        title: "💧 फवारणी, पाऊस व पाणी | Sprays, Rain & Water"
    },

    {
        type: "yesno",
        field: "foliar_spray",
        title: "या आठवड्यात फवारणी केली का?\n(Did you spray this week?)",
        required: true
    },

    {
        type: "yesno",
        field: "rainfall",
        title: "या आठवड्यात पाऊस झाला का?\n(Did it rain this week?)",
        required: true
    },

    {
        type: "yesno",
        field: "irrigation_done",
        title: "या आठवड्यात पाणी दिले का?\n(Was the vineyard irrigated this week?)",
        required: true
    },

    // ==========================================================
    // SECTION 5
    // Notes & consent
    // ==========================================================

    {
        type: "section",
        title: "📜 निरीक्षण व संमती | Notes & Consent"
    },

    {
        type: "paragraph",
        field: "farmer_observation",
        title: "इतर काही निरीक्षण (ऐच्छिक)\n(Anything else you noticed, optional)",
        required: false
    },

    {
        type: "yesno",
        field: "weekly_consent",
        title: "मी दिलेली माहिती KrishiMitra AI संशोधनासाठी वापरण्यास संमती देतो.\n(I agree to allow my weekly observation data to be used for AI research and recommendations.)",
        required: true
    }

];
