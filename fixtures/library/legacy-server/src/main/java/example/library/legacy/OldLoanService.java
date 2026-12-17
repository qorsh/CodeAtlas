package example.library.legacy;

import java.util.List;

public class OldLoanService {
    private static final String NAMESPACE = "example.library.legacy.LoanMapper.";
    private CommonDao sqlDao;
    private SqlSession sqlSession;

    public void borrow(OldLoanVO vo) {
        this.sqlDao.insertBySqlId(NAMESPACE + "insertLoan", vo);
        this.sqlDao.updateBySqlId(NAMESPACE + "markBook", vo);
    }

    public List history(String memberId) {
        return sqlSession.selectList("example.library.legacy.LoanMapper.selectHistory", memberId);
    }

    public String label() {
        return "example.library.legacy.LoanMapper.notAStatement";
    }
}
