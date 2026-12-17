package example.library.server;

import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/library")
public class LoanController {
    private final LoanService loanService;

    public LoanController(LoanService loanService) {
        this.loanService = loanService;
    }

    @PostMapping("/loans")
    public String borrow(@RequestBody LoanForm form) {
        return loanService.borrow(form);
    }

    @GetMapping("/loans")
    public Object monthly(@ModelAttribute LoanQuery query) {
        return loanService.monthly(query);
    }

    @DeleteMapping("/loans/{loanId}")
    public void giveBack(@PathVariable("loanId") long loanId) {
        loanService.giveBack(loanId);
    }
}
