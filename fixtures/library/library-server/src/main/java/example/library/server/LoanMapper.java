package example.library.server;

import java.util.List;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Select;

@Mapper
public interface LoanMapper {

    int insertLoan(LoanForm form);

    List<LoanRow> selectMonthly(LoanQuery query);

    int deleteLoan(long loanId);

    @Select("SELECT COUNT(*) FROM BRANCH WHERE BRANCH_CODE = #{code}")
    int countBranch(String code);
}
