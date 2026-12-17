package example.library.app.ui;

import example.library.app.net.LibraryApi;
import example.library.app.vo.LoanRequest;

public class BorrowScreen {
    private LibraryApi api;
    private String branch;

    // 지점 화면에서 빌리기: 지점까지 채워 보낸다
    public void borrow(String member, String book) {
        LoanRequest request = new LoanRequest();
        request.setMemberId(member);
        request.setBookId(book);
        if (branch != null) {
            request.setBranchCode(branch);
        } else {
            return;
        }
        api.borrow(request);
    }

    public void showMonth(String member, String month) {
        api.monthly(member, month);
    }
}
