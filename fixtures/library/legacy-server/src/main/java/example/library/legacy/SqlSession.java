package example.library.legacy;

import java.util.List;

public interface SqlSession {
    List selectList(String statement, Object param);
}
