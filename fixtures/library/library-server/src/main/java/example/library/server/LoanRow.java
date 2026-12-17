package example.library.server;

import lombok.Data;

@Data
public class LoanRow {
    private long loanId;
    private String bookTitle;
    private String loanedAt;
    private int loanYear;
}
