package example.library.server;

import lombok.Data;

@Data
public class LoanForm {
    private String memberId;
    private String bookId;
    private String branchCode;
    private String memo;
    private String status;
    private String shelf;
}
