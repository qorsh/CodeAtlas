#!/usr/bin/env python3
"""화면과 코드를 잇는 분석, 그리고 지도에 실리는 글을 본다. 지어낸 점심 주문 앱(Android · iOS)과 서버로만 돈다.

  python3 tests/screens_check.py

  · Android 단추 → 메서드: 리스너를 다는 여러 꼴과 onClick 의 분기(switch · when · if)
  · iOS 화면 전환: 스토리보드의 segue, 코드의 performSegue · instantiateViewController
  · 주석 처리한 코드는 보내는 값도 호출도 아니다 · IDE 가 만든 빈 주석 틀은 설명이 아니다
  · 인증 헤더의 값 · 작성자 · 사내 호스트는 결과 파일 어디에도 남지 않는다 · 경로 안의 점 넷 숫자는 그대로 둬 접속 기록과 맞는다
  · 상자의 상한(12개) 뒤에 있는 메서드도 고르면 보인다
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'atlas'))
import mask as masking      # noqa: E402

fails = []


def check(name, ok, detail=''):
    print(('  통과  ' if ok else '  실패  ') + name + (f'  ← {detail}' if detail != '' and not ok else ''))
    if not ok:
        fails.append(name)


def atlas(cfg, *args):
    r = subprocess.run([sys.executable, os.path.join(REPO, 'atlas', 'atlas.py'), '--config', cfg, *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"atlas.py {' '.join(args)} 실패\n{r.stdout}\n{r.stderr}")
    return r.stdout


def build(ws, files, systems, **conf):
    """파일들을 쓰고 설정을 만들어 분석한다 → (유닛들, 선들, 이름 → 메서드, 유닛 이름 → 유닛)."""
    src = os.path.join(ws, 'src')
    for rel, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(src, rel)), exist_ok=True)
        with open(os.path.join(src, rel), 'w', encoding='utf-8') as fh:
            fh.write(text)
    cfg = os.path.join(ws, 'atlas.config.json')
    with open(cfg, 'w', encoding='utf-8') as fh:
        json.dump(dict(name='lunch-check', out='.', store='atlas-store', sources=[dict(name='lunch', path=src)],
                       systems=[dict(dict(name=s['id'], source='lunch', ns=s['id']), **s) for s in systems], **conf), fh, ensure_ascii=False)
    atlas(cfg, 'sync', '--no-fetch')
    return (cfg, *load(ws))


def load(ws):
    recs = json.load(open(os.path.join(ws, 'atlas-data.json'), encoding='utf-8'))
    units = [r for r in recs if r['rt'] == 'unit']
    return units, [r for r in recs if r['rt'] == 'edge'], {u['name'] + '.' + m['n']: m for u in units for m in u.get('m', [])}, {u['name']: u for u in units}


A = 'app/src/main/'
LAYOUT = '<?xml version="1.0" encoding="utf-8"?>\n<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android">\n%s\n</LinearLayout>\n'
view = lambda tag, vid, text='', more='': f'  <{tag} android:id="@+id/{vid}"' + (f' android:text="{text}"' if text else '') + f' {more}/>'
ANDROID = {
    A + 'res/values/strings.xml': '<resources><string name="order">주문하기</string></resources>',
    A + 'res/layout/activity_menu.xml': LAYOUT % '\n'.join([
        view('Button', 'btn_order', '@string/order'), view('Button', 'btn_cancel', '취소'), view('ImageView', 'iv_close'), view('TextView', 'tv_help', '도움말'),
        view('Button', 'btn_a', '가'), view('Button', 'btn_b', '나'), view('Button', 'btn_share', '공유'), view('Button', 'btn_old', '옛 단추'),
        '  <LinearLayout android:id="@+id/ll_coupon"><TextView android:text="쿠폰 쓰기"/></LinearLayout>', view('Button', 'btn_xml', '새로 고침', 'android:onClick="refreshMenu"')]),
    A + 'res/layout/activity_cart.xml': LAYOUT % '\n'.join(view('Button', v, t) for v, t in (('btn_pay', '결제'), ('btn_clear', '비우기'), ('btn_ref', '참조'), ('btn_anon', '익명'), ('btn_field', '필드'), ('btn_made', '만든 것'), ('btn_if', '조건'), ('btn_var', '변수 비교'))),
    A + 'res/layout/activity_review.xml': LAYOUT % '\n'.join(view('Button', v, t) for v, t in (('btn_send', '보내기'), ('btn_photo', '사진'), ('btn_star', '별점'), ('btn_draft', '임시 저장'))),
    A + 'java/lunch/app/MenuActivity.java': """package lunch.app;

public class MenuActivity extends AppCompatActivity implements View.OnClickListener {
    private Button mOrder, mCancel;
    private Button mOld;

    protected void onCreate(Bundle b) {
        setContentView(R.layout.activity_menu);
        mOrder = findViewById(R.id.btn_order);
        mCancel = (Button) findViewById(R.id.btn_cancel);
        mOld = findViewById(R.id.btn_old);
        mOrder.setOnClickListener(this);
        mCancel.setOnClickListener(this);
        findViewById(R.id.iv_close).setOnClickListener(this);
        findViewById(R.id.ll_coupon).setOnClickListener(this);
        findViewById(R.id.btn_a).setOnClickListener(this);
        findViewById(R.id.btn_b).setOnClickListener(this);
        // mOld.setOnClickListener(this);
        /* findViewById(R.id.btn_old).setOnClickListener(v -> placeOrder()); */
    }

    @Override
    public void onClick(View v) {
        int id = v.getId();
        switch (id) {
            case R.id.btn_order: {
                placeOrder();
                break;
            }
            case R.id.btn_cancel:
                cancelOrder();
                break;
            case R.id.iv_close:
                finish();
                break;
            case R.id.btn_a:
            case R.id.btn_b:
                pickSide(v);
                break;
            // case R.id.btn_old: { cancelOrder(); break; }
            case R.id.ll_coupon:
                useCoupon();
            default:
                break;
        }
    }

    private void placeOrder() { }
    private void cancelOrder() { }
    private void pickSide(View v) { }
    private void useCoupon() { }
    public void refreshMenu(View v) { }
}
""",
    A + 'java/lunch/app/CartActivity.java': """package lunch.app;

public class CartActivity extends AppCompatActivity {
    @BindView(R.id.btn_pay) Button pay;
    private Button varBtn;
    private final View.OnClickListener onField = new View.OnClickListener() {
        @Override public void onClick(View v) { saveCart(); }
    };

    protected void onCreate(Bundle b) {
        setContentView(R.layout.activity_cart);
        varBtn = findViewById(R.id.btn_var);
        pay.setOnClickListener(v -> payNow());
        findViewById(R.id.btn_clear).setOnClickListener((View v) -> { clearCart(); });
        findViewById(R.id.btn_ref).setOnClickListener(this::openGuide);
        findViewById(R.id.btn_anon).setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) { showTotal(); }
        });
        findViewById(R.id.btn_field).setOnClickListener(onField);
        findViewById(R.id.btn_made).setOnClickListener(makeListener());
        View.OnClickListener both = new BothListener();
        findViewById(R.id.btn_if).setOnClickListener(new BothListener());
        varBtn.setOnClickListener(new BothListener());
    }

    class BothListener implements View.OnClickListener {
        public void onClick(View v) {
            if (v.getId() == R.id.btn_if) {
                checkStock();
            } else if (v == varBtn) {
                checkPrice();
            }
        }
    }
    private View.OnClickListener makeListener() { return v -> finish(); }
    private void payNow() { }
    private void clearCart() { }
    private void openGuide(View v) { }
    private void showTotal() { }
    private void saveCart() { }
    private void checkStock() { }
    private void checkPrice() { }
}
""",
    A + 'java/lunch/app/ReviewActivity.kt': """package lunch.app

class ReviewActivity : AppCompatActivity(), View.OnClickListener {
    private lateinit var binding: ActivityReviewBinding

    override fun onCreate(b: Bundle?) {
        binding.btnSend.setOnClickListener { sendReview() }
        binding.btnPhoto.setOnClickListener(this)
        binding.btnStar.setOnClickListener(this)
        binding.btnDraft.setOnClickListener(::saveDraft)
    }

    override fun onClick(v: View) {
        when (v.id) {
            R.id.btn_photo -> takePhoto()
            R.id.btn_star -> {
                giveStar()
            }
        }
    }

    private fun sendReview() { }
    private fun takePhoto() { }
    private fun giveStar() { }
    private fun saveDraft(v: View) { }
}
""",
}
JAVA_APP = dict(id='android', lang='java', roots=[A + 'java'])
KT_APP = dict(id='android-kt', lang='kotlin', roots=[A + 'java'])

print('Android 단추: 레이아웃의 단추를 메서드로')
with tempfile.TemporaryDirectory() as ws:
    cfg, units, edges, mem, _ = build(ws, ANDROID, [JAVA_APP, KT_APP])
    ui = lambda name: sorted(x[1] for x in mem[name].get('ui', []))
    check('Android 단추: setOnClickListener(this) 와 switch 분기를 따라 단추가 부르는 메서드에 붙는다', ui('MenuActivity.placeOrder') == ['주문하기'] and ui('MenuActivity.cancelOrder') == ['취소'], (ui('MenuActivity.placeOrder'), ui('MenuActivity.cancelOrder')))
    check('Android 단추: 종류 · 글(@string 포함) · 이벤트 · 레이아웃 파일이 함께 남는다', mem['MenuActivity.placeOrder']['ui'] == [['Button', '주문하기', 'onClick', 'activity_menu.xml']], mem['MenuActivity.placeOrder'].get('ui'))
    check('Android 단추: 한 갈래에 이름표가 둘이면(case A: case B:) 두 단추가 같은 메서드에 붙는다', ui('MenuActivity.pickSide') == ['가', '나'], ui('MenuActivity.pickSide'))
    check('Android 단추: 누를 수 있는 묶음은 안쪽 글을 쓴다', ui('MenuActivity.useCoupon') == ['쿠폰 쓰기'], ui('MenuActivity.useCoupon'))
    check('Android 단추: 부르는 메서드가 없는 갈래(finish() 뿐)는 onClick 에 남는다', 'iv_close' in ui('MenuActivity.onClick'), ui('MenuActivity.onClick'))
    check('Android 단추: 주석 처리한 리스너와 갈래는 잇지 않는다', '옛 단추' not in json.dumps([m.get('ui') for m in mem.values()], ensure_ascii=False))
    check('Android 단추: 레이아웃의 android:onClick 은 그 화면의 메서드로', ui('MenuActivity.refreshMenu') == ['새로 고침'], ui('MenuActivity.refreshMenu'))
    got = {k: ui('CartActivity.' + k) for k in ('payNow', 'clearCart', 'openGuide', 'showTotal', 'saveCart', 'makeListener', 'checkStock', 'checkPrice')}
    check('Android 단추: 람다 · 메서드 참조 · 익명 클래스', (got['payNow'], got['clearCart'], got['openGuide'], got['showTotal']) == (['결제'], ['비우기'], ['참조'], ['익명']), got)
    check('Android 단추: 필드에 담은 리스너 · 리스너를 돌려주는 메서드', (got['saveCart'], got['makeListener']) == (['필드'], ['만든 것']), got)
    check('Android 단추: 따로 만든 리스너 클래스의 if (v.getId() == R.id.x) · else if (v == 변수)', (got['checkStock'], got['checkPrice']) == (['조건'], ['변수 비교']), got)
    got = {k: ui('ReviewActivity.' + k) for k in ('sendReview', 'takePhoto', 'giveStar', 'saveDraft')}
    check('Android 단추: Kotlin 의 뷰 바인딩 · 뒤에 붙인 람다 · when (v.id) · ::참조', got == dict(sendReview=['보내기'], takePhoto=['사진'], giveStar=['별점'], saveDraft=['임시 저장']), got)
    before = json.load(open(os.path.join(ws, 'atlas-manifest.json'), encoding='utf-8'))['version']
    p = os.path.join(ws, 'src', A, 'res', 'layout', 'activity_menu.xml')
    text = open(p, encoding='utf-8').read()
    open(p, 'w', encoding='utf-8').write(text.replace('"취소"', '"주문 취소"'))
    atlas(cfg, 'sync', '--no-fetch')
    check('Android 단추: 레이아웃만 고쳐도 다시 분석한다', [x[1] for x in load(ws)[2]['MenuActivity.cancelOrder']['ui']] == ['주문 취소'])

SB = """<?xml version="1.0" encoding="UTF-8"?>
<document type="com.apple.InterfaceBuilder3.CocoaTouch.Storyboard.XIB" version="3.0" initialViewController="v-login"><scenes>
<scene sceneID="s1"><objects><viewController id="v-login" customClass="LunchGateViewController" sceneMemberID="viewController">
  <connections><segue destination="v-nav" kind="show" identifier="toMenu" id="g1"/><segue destination="v-terms" kind="presentation" identifier="toTerms" id="g2"/></connections></viewController></objects></scene>
<scene sceneID="s2"><objects><navigationController id="v-nav" sceneMemberID="viewController"><connections><segue destination="v-menu" kind="relationship" relationship="rootViewController" id="g3"/></connections></navigationController></objects></scene>
<scene sceneID="s3"><objects><viewController id="v-menu" customClass="MenuViewController" sceneMemberID="viewController">
  <view key="view" id="vw"><subviews><button id="b1"><state key="normal" title="설정"/><connections><segue destination="v-set" kind="show" id="g4"/></connections></button></subviews></view>
  </viewController></objects></scene>
<scene sceneID="s4"><objects><viewController storyboardIdentifier="TrayScreen" id="v-set" customClass="TrayViewController" sceneMemberID="viewController"/></objects></scene>
<scene sceneID="s5"><objects><viewController id="v-terms" customClass="TermsViewController" sceneMemberID="viewController"/></objects></scene>
</scenes></document>
"""
IOS = {
    'ios/Main.storyboard': SB,
    'ios/LunchGateViewController.m': """#import "LunchGateViewController.h"
#define kTerms @"toTerms"
@implementation LunchGateViewController
- (void)loginTapped:(id)sender { [self performSegueWithIdentifier:@"toMenu" sender:self]; }
- (void)termsTapped:(id)sender { [self performSegueWithIdentifier:kTerms sender:nil]; }
- (void)nothing { // [self performSegueWithIdentifier:@"toMenu" sender:self];
}
- (void)wrongName { [self performSegueWithIdentifier:@"toNowhere" sender:self]; }
@end
""",
    'ios/MenuViewController.m': """@implementation MenuViewController
- (void)openSetting { UIViewController *vc = [self.storyboard instantiateViewControllerWithIdentifier:@"TrayScreen"]; [self presentViewController:vc animated:YES completion:nil]; }
@end
""",
    'ios/TrayViewController.m': '@implementation TrayViewController\n- (void)viewDidLoad { }\n@end\n',
    'ios/TermsViewController.m': '@implementation TermsViewController\n- (void)viewDidLoad { }\n@end\n',
}
print('iOS 화면 전환: segue 로 여는 화면')
with tempfile.TemporaryDirectory() as ws:
    _, units, edges, mem, by = build(ws, IOS, [dict(id='ios', lang='objc', roots=['ios'])])
    nav = lambda x: [[units[t]['name'], a, k] for t, a, k, f in x.get('nav', [])]
    L = 'LunchGateViewController.'
    check('iOS 화면 전환: performSegueWithIdentifier: 이 내비게이션 컨트롤러 안의 실제 화면으로 이어진다', nav(mem[L + 'loginTapped:']) == [['MenuViewController', 'toMenu', 'show']], nav(mem[L + 'loginTapped:']))
    check('iOS 화면 전환: 상수에 담은 식별자도 푼다', nav(mem[L + 'termsTapped:']) == [['TermsViewController', 'toTerms', 'presentation']], nav(mem[L + 'termsTapped:']))
    check('iOS 화면 전환: 주석 처리한 호출과 스토리보드에 없는 이름은 잇지 않는다', not mem[L + 'nothing'].get('nav') and not mem[L + 'wrongName'].get('nav'))
    check('iOS 화면 전환: 단추에 바로 이은 segue 는 화면(유닛)에 단추의 글과 함께 남는다', nav(by['MenuViewController']) == [['TrayViewController', '설정', 'show']], nav(by['MenuViewController']))
    check('iOS 화면 전환: 이름으로 화면을 만들어 여는 것(instantiateViewController…)도 잇는다', nav(mem['MenuViewController.openSetting']) == [['TrayViewController', 'TrayScreen', 'open']], nav(mem['MenuViewController.openSetting']))
    es = {(units[e['s']]['name'], units[e['t']]['name']) for e in edges if e['k'] == 'nav'}
    check('iOS 화면 전환: 유닛 사이에 화면 전환 선이 생긴다', es == {('LunchGateViewController', 'MenuViewController'), ('LunchGateViewController', 'TermsViewController'), ('MenuViewController', 'TrayViewController')}, es)
with tempfile.TemporaryDirectory() as ws:
    swift = {'ios/Main.storyboard': SB, 'ios/LunchGateViewController.swift': """class LunchGateViewController: UIViewController {
    enum Route { static let terms = "toTerms" }
    func login() { performSegue(withIdentifier: "toMenu", sender: self) }
    func terms() { performSegue(withIdentifier: Route.terms, sender: nil) }
}
"""}
    for n in ('Menu', 'Tray', 'Terms'):
        swift[f'ios/{n}ViewController.swift'] = f'class {n}ViewController: UIViewController {{\n    func load() {{ }}\n}}\n'
    _, units, edges, mem, by = build(ws, swift, [dict(id='ios', lang='swift', roots=['ios'])])
    got = {k: [[units[t]['name'], a] for t, a, _, _ in mem['LunchGateViewController.' + k].get('nav', [])] for k in ('login', 'terms')}
    check('iOS 화면 전환: Swift 의 performSegue(withIdentifier:) 도 잇는다', got == dict(login=[['MenuViewController', 'toMenu']], terms=[['TermsViewController', 'toTerms']]), got)

# 보내는 값: 앱의 두 화면이 모두 pickedAt 을 주석 처리했다. 서버는 받을 수 있지만 나가지 않는 값이다
ORDER = {
    'app/src/main/java/lunch/app/OrderApi.java': """package lunch.app;

public interface OrderApi {
    @POST("/lunch/order")
    Call<Void> order(/*@Header("Trace") String trace, @Query("oldKey") String oldKey,*/ @Body OrderParam param);
    @GET("/lunch/list")
    Call<Void> list(@Query("day") String day /*, @Query("pickedAt") String pickedAt */);
}
""",
    'app/src/main/java/lunch/app/OrderParam.java': """package lunch.app;

public class OrderParam {
    private String menuId;
    private String pickedAt;
    private int count;
    public void setMenuId(String v) { menuId = v; }
    public void setPickedAt(String v) { pickedAt = v; }
}
""",
    'app/src/main/java/lunch/app/OrderScreen.java': """package lunch.app;

public class OrderScreen {
    OrderApi orderApi;
    void send() {
        OrderParam p = new OrderParam();
        p.setMenuId("1");
//        p.setPickedAt(today());
        orderApi.order(p);
        /* orderApi.list("today"); */
    }
    void again() {
        OrderParam p = new OrderParam();
        p.setMenuId("2");
        /* p.setPickedAt(today()); */
        orderApi.order(p);
    }
    String today() { return ""; }
}
""",
    'ios/OrderSender.m': """@implementation OrderSender
- (void)send {
    NSDictionary *d = @{ @"menuId" : self.menuId,
                         //  @"pickedAt" : self.pickedAt,
                         /* @"memo" : self.memo, */
                         @"count" : @1 };
    [manager POST:@"/lunch/order" parameters:d success:nil failure:nil];
    // [manager POST:@"/lunch/list" parameters:@{@"pickedAt": x} success:nil failure:nil];
}
@end
""",
    'server/src/main/java/lunch/server/OrderController.java': """package lunch.server;

@RestController
public class OrderController {
    @PostMapping("/lunch/order")
    public void order(@RequestBody OrderForm form) { }
    @GetMapping("/lunch/list")
    public void list(@RequestParam("day") String day, @RequestParam(value = "pickedAt", required = false) String pickedAt) { }
}
""",
    'server/src/main/java/lunch/server/OrderForm.java': 'package lunch.server;\n\npublic class OrderForm {\n    private String menuId;\n    private String pickedAt;\n    private int count;\n}\n',
}
print('주석 처리한 코드: 보내는 값도 호출도 아니다')
with tempfile.TemporaryDirectory() as ws:
    _, units, edges, mem, _ = build(ws, ORDER, [dict(id='app', lang='java', roots=['app/src/main/java']), dict(id='ios', lang='objc', roots=['ios']), dict(id='server', lang='java', roots=['server/src/main/java'])])
    sent = lambda name: [[r[0] for r in s['rows'] if r[1]] for s in mem[name].get('send', [])]
    x = mem['OrderApi.order'].get('send', [{}])[0]
    check('주석 처리한 코드: 모든 화면이 채우기를 주석 처리한 필드는 보내는 값이 아니다 (기본형 필드는 0 으로 나간다)', sent('OrderApi.order') == [['menuId', 'count']] and x.get('unset') == ['pickedAt'], x)
    check('주석 처리한 코드: 매개변수 자리의 @Query 는 보내는 값이 아니다', sent('OrderApi.list') == [['day']], sent('OrderApi.list'))
    check('주석 처리한 코드: 사전 안의 줄은 보내는 키가 아니고, 주석 처리한 요청은 호출이 아니다', sent('OrderSender.send') == [['menuId', 'count']] and len(mem['OrderSender.send'].get('h', [])) == 1, (sent('OrderSender.send'), mem['OrderSender.send'].get('h')))
    calls = [units[t]['m'][tm]['n'] for t, tm in mem['OrderScreen.send'].get('c', [])]
    check('주석 처리한 코드: 메서드 호출로 세지 않는다', 'order' in calls and 'list' not in calls and 'today' not in calls, calls)

DOCS = {'src/Docs.java': """package lunch;

/**
 * @author 김 도 시 (주문팀, kimdosi@lunch.example)
 * @since 2020. 1. 1.
 */
public class Docs {
    /**
     *
     * @param menuId
     * @param count
     * @return
     * @throws Exception
     */
    public int empty(String menuId, int count) throws Exception { return 0; }

    /**
     * 주문을 넣는다.
     * @param menuId
     * @param count 몇 그릇인지
     * @return
     * @author Park Lunch Box
     */
    public int told(String menuId, int count) { return 0; }

    /**
     * @param menuId
     *        고른 메뉴의 번호
     */
    public int nextLine(String menuId) { return 0; }

    /* (non-Javadoc)
     * @see lunch.Base#stub()
     */
    public void stub() { }

    // TODO Auto-generated method stub
    public void auto() { }

    /**
     * Method Name : label
     * 작성일 : 2020. 1. 1.
     * 작성자 : 이 도시락 (배달팀)
     * Description :
     */
    public void label() { }

    /*
    @Override
    public void old() { run(); }
    */
    public void disabled() { }

    // 오래된 것을 지운다
    // cache.clear();
    public void cleanup() { }
}
""", 'ios/Docs.m': """@implementation Docs
/*
#pragma mark - Navigation

// In a storyboard-based application, you will often want to do a little preparation before navigation
- (void)prepareForSegue:(UIStoryboardSegue *)segue sender:(id)sender {
    // Get the new view controller using [segue destinationViewController].
    // Pass the selected object to the new view controller.
}
*/
- (void)goBack:(id)sender { }
/// <#Description#>
/// @param sender <#sender description#>
- (void)holder:(id)sender { }
@end
"""}
print('빈 주석 틀: 설명으로 읽지 않는다')
with tempfile.TemporaryDirectory() as ws:
    _, units, edges, mem, by = build(ws, DOCS, [dict(id='s', lang='java', roots=['src']), dict(id='i', lang='objc', roots=['ios'])])
    d = {k.split('.')[1]: m.get('d', '') for k, m in mem.items()}
    check('빈 주석 틀: 이름만 있는 @param · @return · @throws 뿐이면 설명이 없다', d['empty'] == '', d['empty'])
    check('빈 주석 틀: 사람이 쓴 설명은 남고 빈 태그만 빠진다', d['told'] == '주문을 넣는다. @param count 몇 그릇인지 @author ‹가림›', d['told'])
    check('빈 주석 틀: 설명을 다음 줄에 적은 @param 은 남긴다', '고른 메뉴의 번호' in d['nextLine'], d['nextLine'])
    check('빈 주석 틀: (non-Javadoc) · Auto-generated · 이름표와 관리 정보(작성일 · 작성자)뿐인 틀', (d['stub'], d['auto'], d['label'], by['Docs'].get('doc', '')) == ('', '', '', ''), (d['stub'], d['auto'], d['label'], by['Docs'].get('doc')))
    check('빈 주석 틀: 주석 처리한 코드는 설명이 아니고, 그 곁의 설명은 남는다', (d['disabled'], d['cleanup']) == ('', '오래된 것을 지운다'), (d['disabled'], d['cleanup']))
    check('빈 주석 틀: Xcode 가 만든 틀과 <#자리표#>', (d['goBack:'], d['holder:']) == ('', ''), (d['goBack:'], d['holder:']))

AUTH = 'Author' + 'ization'
V = dict(objc='lunchkey_77ab', java='menu-pass-31', const='sidedish_5520', put='soupbowl', line='Lunch tray204', cookie='SID=rice88')
HOSTS = ['gate.lunch.internal', 'db.kitchen.intra', 'api.corp.lunch-box.com', 'order.lunchhouse.example', 'cook01']
SECRET = {
    'ios/Net.m': f"""#define kLunchHeader @"{V['const']}"
@implementation Net
// 연결 시험은 cook01 에서, 개발 서버는 https://order.lunchhouse.example/a 로 한다
- (void)plain {{ [req setValue:@"{V['objc']}" forHTTPHeaderField:@"{AUTH}"]; [req setValue:@"application/json" forHTTPHeaderField:@"Content-Type"]; }}
- (void)named {{ NSString *mine = @"{V['const']}"; [req setValue:mine forHTTPHeaderField:@"X-Api-Key"]; }}
@end
""",
    'src/Net.java': f"""package lunch;

public class Net {{
    static final String TRAY_VALUE = "{V['const']}";
    /** 요청 예: addHeader("{AUTH}", "{V['java']}") · 서버는 gate.lunch.internal에 있다. db.kitchen.intra:1521 · https://api.corp.lunch-box.com/v1 */
    void add(Request.Builder b) {{ b.addHeader("{AUTH}", "{V['java']}"); b.addHeader("menu-type", "menu-list-7"); }}
    void put(HttpHeaders headers) {{ headers.put(HttpHeaders.{AUTH.upper()}, "{V['put']}"); headers.set("Cookie", "{V['cookie']}"); }}
    void konst(Request.Builder b) {{ b.header("X-Auth-Token", TRAY_VALUE); }}
    @Headers("{AUTH}: {V['line']}")
    void line() {{ }}
    @GetMapping("/lunch/1.2.3.4/items")
    public void items() {{ }}
}}
""",
}
print('가리기: 인증 헤더 · 작성자 · 사내 호스트')
with tempfile.TemporaryDirectory() as ws:
    cfg, units, edges, mem, _ = build(ws, SECRET, [dict(id='i', lang='objc', roots=['ios']), dict(id='s', lang='java', roots=['src'])], mask=dict(hosts=['*.lunchhouse.example', 'cook01']))
    out = os.path.join(ws, 'out')
    atlas(cfg, 'site', os.path.join(REPO, 'code-atlas.html'), out)
    files = [os.path.join(d, f) for d, _, fs in os.walk(ws) if '/src' not in d[len(ws):] for f in fs if f != 'atlas.config.json' and 'atlas-store' not in d]
    text = {f: open(f, encoding='utf-8', errors='replace').read() for f in files}
    check('인증 헤더: 값이 지도 데이터 · 내보낸 사이트 어디에도 없다 (ObjC · Java, 상수 · 변수에 담은 것까지)', any('/out/' in f for f in files) and not [(os.path.basename(f), v[:4]) for f, t in text.items() for v in V.values() if v in t], [(os.path.basename(f), v) for f, t in text.items() for v in V.values() if v in t])
    check('인증 헤더: 값이 적혀 있다는 것은 남고, 다른 헤더의 문자열은 그대로 둔다', mem['Net.plain'].get('lit') == ['‹가림›'] and 'menu-list-7' in mem['Net.add'].get('lit', []), (mem['Net.plain'].get('lit'), mem['Net.add'].get('lit')))
    check('사내 호스트: *.internal · *.intra · 공개 도메인 아래의 corp 구역 · 설정(mask.hosts)에 적은 도메인', not [(os.path.basename(f), h) for f, t in text.items() for h in HOSTS if h in t], [(os.path.basename(f), h) for f, t in text.items() for h in HOSTS if h in t])
    check('경로 안의 점 넷 숫자: 라우트에서는 가리지 않는다', mem['Net.items'].get('route') == 'GET /lunch/1.2.3.4/items', mem['Net.items'].get('route'))
    log = os.path.join(ws, 'access.log')
    open(log, 'w').write('198.51.100.7 - - [02/Dec/2026:10:00:00 +0900] "GET /lunch/1.2.3.4/items HTTP/1.1" 500 12\n' * 3)
    atlas(cfg, 'ingest', log)
    rt = json.load(open(os.path.join(ws, 'atlas-runtime.json'), encoding='utf-8'))
    check('경로 안의 점 넷 숫자: 접속 로그의 요청이 그 API 에 맞는다', rt.get('matched') == 3 and any(r.get('route') == 'GET /lunch/1.2.3.4/items' for r in rt.get('routes', [])), {k: rt.get(k) for k in ('total', 'matched', 'routes')})

print('가리기 규칙: 글 하나씩')
mk, mh = masking.Masker(), masking.Masker({'hosts': ['lunchhouse.example', '.soup.co.kr', 'cook01']})
for title, m, src, want in [
    ('인증 헤더: Swift', mk, f'r.setValue("abc", forHTTPHeaderField: "{AUTH}")', f'r.setValue("‹가림›", forHTTPHeaderField: "{AUTH}")'),
    ('인증 헤더: 사전 · 첨자 · Kotlin 의 to', mk, 'h["Cookie"] = "abc"; {"X-Api-Key": "abc"} mapOf("X-Auth-Token" to "abc")', 'h["Cookie"] = "‹가림›"; {"X-Api-Key": "‹가림›"} mapOf("X-Auth-Token" to "‹가림›")'),
    ('인증 헤더: @Header 매개변수의 기본값', mk, f'fun a(@Header("{AUTH}") h: String = "abc")', f'fun a(@Header("{AUTH}") h: String = "‹가림›")'),
    ('인증 헤더: 머리말 · 자리표 · 변수는 값이 아니다', mk, f'addHeader("{AUTH}", "Bearer " + t) · addHeader("{AUTH}", "Bearer %s") · @Header("{AUTH}") String a, @Header("Time") String b', f'addHeader("{AUTH}", "Bearer " + t) · addHeader("{AUTH}", "Bearer %s") · @Header("{AUTH}") String a, @Header("Time") String b'),
    ('인증 헤더: 설명 문장은 둔다', mk, f'{AUTH}: required · "{AUTH} failed", "retry"', f'{AUTH}: required · "{AUTH} failed", "retry"'),
    ('작성자: 줄 끝까지 (여러 낱말 · 한글 · 괄호 · 메일)', mk, '@author 김 도 시 (주문팀, kim@lunch.example)\n@author Park Lunch Box <p@lunch.example>\n설명', '@author ‹가림›\n@author ‹가림›\n설명'),
    ('작성자: 이어진 다음 태그는 남긴다', mk, '@author Kim Do Si @since 2020', '@author ‹가림› @since 2020'),
    ('작성자: Created by 이름 on 날짜', mk, 'Created by kim_ds on 2019. 1. 2.', 'Created by ‹가림› on 2019. 1. 2.'),
    ('사내 호스트: 우리말 조사가 붙은 것', mk, 'gate.lunch.internal에 붙는다 · 10.1.2.3으로', '‹가림›에 붙는다 · ‹IP›으로'),
    ('사내 호스트: 패키지 이름은 두고', mk, 'com.lunch.internal.Menu · Store.local', 'com.lunch.internal.Menu · Store.local'),
    ('사내 호스트: mask.hosts 는 그 도메인과 아래의 이름만', mh, 'https://A.lunchhouse.example/x · cook01 · cook012 · b.soup.co.kr가 · hotsoup.co.kr', 'https://‹가림›/x · ‹가림› · cook012 · ‹가림›가 · hotsoup.co.kr'),
    ('경로 안의 점 넷 숫자는 두고, 호스트 자리와 늘어놓은 주소는 가린다', mk, '/lunch/1.2.3.4/items · http://1.2.3.4/items · 10.0.0.1/10.0.0.2 · /10.1.2.3:80', '/lunch/1.2.3.4/items · http://‹IP›/items · ‹IP›/‹IP› · /‹IP›:80'),
]:
    got = m.text(src)
    check(f'가리기 규칙: {title}', got == want and m.text(got) == got, got)
check('가리기 규칙: 지도를 잇는 글에서는 경로 안의 사설 대역 숫자도 두고, 주소는 가린다', mk.struct('GET /proxy/10.1.2.3/x') == 'GET /proxy/10.1.2.3/x' and mk.struct('http://10.1.2.3/x') == 'http://‹IP›/x', mk.struct('GET /proxy/10.1.2.3/x'))

print('상자의 상한: 고른 메서드는 가려지지 않는다')
if shutil.which('node'):
    with tempfile.TemporaryDirectory() as ws:
        many = {'src/Kitchen.java': 'package lunch;\n\npublic class Kitchen {\n' + ''.join(f'    void step{i}() {{ }}\n' for i in range(20)) + '}\n',
                'src/Table.java': 'package lunch;\n\npublic class Table {\n    Kitchen kitchen;\n    void serve() { ' + ' '.join(f'kitchen.step{i}();' for i in range(3, 20)) + ' }\n}\n'}
        build(ws, dict(many, **IOS), [dict(id='s', lang='java', roots=['src']), dict(id='i', lang='objc', roots=['ios'])])
        r = subprocess.run(['node', os.path.join(REPO, 'tests', 'viewer-smoke.js'), os.path.join(REPO, 'code-atlas.html'), ws], capture_output=True, text=True, timeout=120)
        line = next((x for x in r.stdout.splitlines() if x.startswith('상한 뒤의 메서드')), '')
        check('상자의 상한: 열두 개 뒤의 메서드를 고르거나 그 메서드가 흐름에 걸리면 상자에 나오고, 놓으면 돌아온다', r.returncode == 0 and '유닛 1개' in line and '한 번에 17개' in line and '화면 전환: 4곳' in r.stdout, (line, r.stderr[-600:]))
else:
    print('  건너뜀  Node 가 없습니다')

print('모두 통과' if not fails else f'실패 {len(fails)}건: ' + ', '.join(fails))
sys.exit(1 if fails else 0)
