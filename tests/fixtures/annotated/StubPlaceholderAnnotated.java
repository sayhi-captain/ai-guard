// Annotated rule fixture for AI-HYGIENE-008 (stub / placeholder implementations)
public class StubPlaceholderAnnotated {

    public String exportReport(String id) {
        // expect: AI-HYGIENE-008-STUB-PLACEHOLDER
        throw new UnsupportedOperationException("not implemented yet");
    }

    public String syncInventory(String id) {
        // expect: AI-HYGIENE-008-STUB-PLACEHOLDER
        throw new NotImplementedException();
    }

    public String buildSummary(String id) {
        // expect: AI-HYGIENE-008-STUB-PLACEHOLDER
        // TODO implement real summary
        return null;
    }

    public java.util.List<String> immutableView() {
        // ok: AI-HYGIENE-008-STUB-PLACEHOLDER
        throw new UnsupportedOperationException("read-only view");
    }

    public int realWork(int a) {
        // ok: AI-HYGIENE-008-STUB-PLACEHOLDER
        // TODO(ORDER-123) tune the retry window after load test
        return a + 1;
    }
}
