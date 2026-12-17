package example.library.server;

import lombok.Data;

@Data
public class LoanQuery {
    private String memberId;
    private String month;
}
