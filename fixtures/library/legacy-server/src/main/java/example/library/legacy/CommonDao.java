package example.library.legacy;

public interface CommonDao {
    int insertBySqlId(String sqlId, Object param);
    int updateBySqlId(String sqlId, Object param);
}
