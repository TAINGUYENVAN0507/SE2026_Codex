package vn.se2026t05.bienban;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.junit.Test;

public class ServerAddressTest {

    /** App chỉ lưu địa chỉ gốc mà trang kết nối đã chuẩn hóa: cùng bảng ca test với trang đó. */
    @Test
    public void onlyAcceptsTheAddressesTheConnectPageProduces() throws Exception {
        List<String> lines = Files.readAllLines(Path.of("../../server-address-cases.tsv"), StandardCharsets.UTF_8);
        int checked = 0;
        for (String line : lines) {
            if (line.isEmpty() || line.startsWith("#")) continue;
            String[] columns = line.split("\t", -1);
            String typed = columns[0];
            String saved = columns[1];
            assertEquals(typed, !saved.isEmpty() && typed.equals(saved), ServerAddress.isAllowed(typed));
            if (!saved.isEmpty()) assertTrue(saved, ServerAddress.isAllowed(saved));
            checked++;
        }
        assertTrue(checked > 20);
    }
}
