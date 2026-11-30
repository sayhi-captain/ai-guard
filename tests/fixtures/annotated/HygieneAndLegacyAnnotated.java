// Annotated rule fixture (C3: inline expect/ok test annotations)
public class HygieneAndLegacyAnnotated {

    public void checkCommentedBlock() {
        // expect: AI-HYGIENE-006-COMMENTED-CODE
        // int oldA = compute(1);
        // int oldB = compute(2);
        // return oldA + oldB;
        int clean = 42;
        System.out.println(clean);
    }

    public void checkNormalComments() {
        // ok: AI-HYGIENE-006-COMMENTED-CODE
        // This is a normal prose explanation
        // describing business intent clearly
        // without any commented-out source code
        int value = 1;
        System.out.println(value);
    }

    public void processOrder() {
        System.out.println("v1");
    }

    // expect: AI-HYGIENE-007-DUPLICATE-VARIANT
    public void processOrderV2() {
        System.out.println("v2");
    }

    // ok: AI-HYGIENE-007-DUPLICATE-VARIANT
    public void handleApiV2() {
        System.out.println("no original handleApi exists");
    }

    public void checkJava8Syntax() {
        // expect: LEGACY-001-SYNTAX
        var bad = "java10";
        // ok: LEGACY-001-SYNTAX
        String good = "java8";
        System.out.println(bad + good);
    }

    // expect: LEGACY-009-TEST-RUNNER
    @ExtendWith(SpringExtension.class)
    static class BadRunnerSample {}

    // ok: LEGACY-009-TEST-RUNNER
    @RunWith(SpringRunner.class)
    static class GoodRunnerSample {}

    public boolean checkValidity(boolean hasDialed, boolean isValid) {
        // expect: LESSON-006-STATE-GUARD
        if (hasDialed || isValid) {
            return true;
        }
        // ok: LESSON-006-STATE-GUARD
        return isValid;
    }
}
