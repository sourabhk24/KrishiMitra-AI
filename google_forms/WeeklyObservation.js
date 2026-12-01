/**
 * ============================================================
 * KrishiMitra AI
 * WeeklyObservation.js
 * Entry point for Weekly Farm Observation Form
 * ============================================================
 */

function createWeeklyObservationForm() {

    const form = createKrishiMitraForm("weekly");   // title + intro: PublicText.js

    buildForm(form, WEEKLY_QUESTIONS);

    printFormLinks(form);

    return form;

}
