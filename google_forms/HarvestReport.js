/**
 * ============================================================
 * KrishiMitra AI
 * HarvestReport.js
 * Entry point for Harvest Report Form
 * ============================================================
 */

function createHarvestReportForm() {

    const form = createKrishiMitraForm("harvest");   // title + intro: PublicText.js

    buildForm(form, HARVEST_QUESTIONS);

    printFormLinks(form);

}
