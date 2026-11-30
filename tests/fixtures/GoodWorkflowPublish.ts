export function publishMetrics(metricName: string) {
    console.log("Publishing metric: " + metricName);
}

export function saveDraft(docId: string) {
    console.log("Saving draft for: " + docId);
}

export const releaseNotes = "This release notes mentions saveDraft feature";
