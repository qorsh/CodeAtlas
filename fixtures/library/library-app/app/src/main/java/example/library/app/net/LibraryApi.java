package example.library.app.net;

import example.library.app.vo.LoanRequest;
import example.library.app.vo.LoanResult;
import retrofit2.Call;
import retrofit2.http.Body;
import retrofit2.http.GET;
import retrofit2.http.POST;
import retrofit2.http.Query;

public interface LibraryApi {

    // 대출 등록
    @POST("/library/loans")
    Call<LoanResult> borrow(@Body LoanRequest request);

    // 한 달 대출 목록
    @GET("/library/loans")
    Call<LoanResult> monthly(@Query("memberId") String memberId, @Query("month") String month);
}
