package example.library.server;

import java.util.List;

public class LoanService {
    private final LoanMapper loanMapper;

    public LoanService(LoanMapper loanMapper) {
        this.loanMapper = loanMapper;
    }

    public static class LoanRequestInvalidException extends RuntimeException {
        public LoanRequestInvalidException(String message) { super(message); }
    }

    public String borrow(LoanForm form) {
        requireText(form.getMemberId(), "memberId");
        requireText(form.getBookId(), "bookId");
        requireText(form.getBranchCode(), "branchCode");
        form.setStatus("OUT");
        form.setShelf(form.getBranchCode());
        loanMapper.insertLoan(form);
        return "ok";
    }

    public List<LoanRow> monthly(LoanQuery query) {
        return loanMapper.selectMonthly(query);
    }

    public void giveBack(long loanId) {
        loanMapper.deleteLoan(loanId);
    }

    private void requireText(String value, String name) {
        if (value == null || value.trim().isEmpty()) {
            throw new LoanRequestInvalidException(name + " is required.");
        }
    }
}
