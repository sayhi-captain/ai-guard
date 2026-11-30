export async function publishWorkflow(workflowId: string) {
    // LSN-001: 发布前错误逆向调用草稿接口
    await updateDraft(workflowId);
    return true;
}
