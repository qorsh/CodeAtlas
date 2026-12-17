package example.library.app.ui;

import example.library.app.net.LibraryApi;
import example.library.app.vo.LoanRequest;

public class QuickBorrowScreen {
    private LibraryApi api;

    // 바로 빌리기 버튼: 지점을 넣지 않고 보낸다 (서버는 지점을 필수로 본다)
    public void quickBorrow(String member, String book) {
        LoanRequest request = new LoanRequest();
        request.setMemberId(member);
        request.setBookId(book);
        request.setNote("quick");
//        request.setBranchCode(lastBranch);
        api.borrow(request);
    }
}
