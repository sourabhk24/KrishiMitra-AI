/**
 * ============================================================
 * KrishiMitra AI
 * FarmerRegistration.js
 * Entry point for Farmer Registration Form
 * ============================================================
 */

function createFarmerRegistration() {

    const form = createKrishiMitraForm("registration");   // title + intro: PublicText.js

    buildForm(form, FARMER_QUESTIONS);

    printFormLinks(form);

    return form;

}