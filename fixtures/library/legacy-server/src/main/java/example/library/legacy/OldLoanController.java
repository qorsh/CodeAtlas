package example.library.legacy;

import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/old")
public class OldLoanController {
    private OldLoanService service;

    @PostMapping("/loans")
    public String borrow(@RequestBody OldLoanVO vo) {
        service.borrow(vo);
        return "ok";
    }

    @GetMapping("/members/{id}/loans")
    public Object history(@PathVariable("id") String id) {
        return service.history(id);
    }
}
