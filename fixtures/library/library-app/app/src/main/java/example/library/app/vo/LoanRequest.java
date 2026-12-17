package example.library.app.vo;

import com.google.gson.annotations.SerializedName;

public class LoanRequest {
    private String memberId;        // 회원 번호
    private String bookId;          // 책 번호
    private String branchCode;      // 빌린 지점
    @SerializedName("memo")
    private String note;            // 남길 말 (보낼 때 이름은 memo)

    public void setMemberId(String memberId) { this.memberId = memberId; }
    public void setBookId(String bookId) { this.bookId = bookId; }
    public void setBranchCode(String branchCode) { this.branchCode = branchCode; }
    public void setNote(String note) { this.note = note; }
}
