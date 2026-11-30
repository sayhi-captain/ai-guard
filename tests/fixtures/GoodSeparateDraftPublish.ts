export async function publishSop(sopId: string) {
    return api.post('/sop/publish', { sopId });
}

export async function saveDraft(sopId: string) {
    return api.post('/sop/draft', { sopId });
}
