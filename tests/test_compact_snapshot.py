"""Compact and interactive views of Playwright's AI snapshot, changes and paging."""

from src.services.browser import compact

SAMPLE = """\
- generic [ref=e1]:
  - banner [ref=e2]:
    - link "Home" [ref=e3] [cursor=pointer]:
      - /url: /
      - img "Logo" [ref=e4]
    - link [ref=e5] [cursor=pointer]:
      - /url: /cart
      - img "Cart" [ref=e6]
    - navigation "Main" [ref=e7]:
      - list [ref=e8]:
        - listitem [ref=e9]:
          - link "Docs" [ref=e10] [cursor=pointer]:
            - /url: /docs
        - listitem [ref=e11]:
          - link "Blog" [ref=e12] [cursor=pointer]:
            - /url: /blog
  - main [ref=e13]:
    - heading "Welcome" [level=1] [ref=e14]
    - paragraph [ref=e15]:
      - text: Read the
      - link "guide" [ref=e16] [cursor=pointer]:
        - /url: /guide
      - text: ", then sign in."
    - 'link "Issues (38)" [ref=e17] [cursor=pointer]':
      - /url: /issues
      - generic [ref=e18]: Issues
      - generic [ref=e19]: "38"
    - table [ref=e20]:
      - rowgroup [ref=e21]:
        - row [ref=e22]:
          - cell "Plan Pro 10 USD" [ref=e23]:
            - text: Plan Pro
            - generic [ref=e24]: 10 USD
    - generic [ref=e25] [cursor=pointer]: Open menu
    - textbox "Email" [ref=e26]:
      - /placeholder: you@example.com
    - checkbox "Remember me" [checked] [ref=e27]
    - button "Sign in" [disabled] [ref=e28]
    - combobox "Plan" [ref=e29]: Free
    - generic [ref=e30]:
      - generic [ref=e31]
"""


def test_compact_keeps_every_element_and_text_without_wrappers():
    lines = compact.render_lines(SAMPLE, "compact")
    assert lines == [
        "banner [e2]",
        " [Home](e3)",
        " [Cart](e5)",
        ' navigation "Main" [e7]',
        "  [Docs](e10)",
        "  [Blog](e12)",
        "main [e13]",
        ' h1 "Welcome" [e14]',
        " Read the [guide](e16), then sign in.",
        " [Issues (38)](e17)",
        " table [e20]",
        "  Plan Pro 10 USD",
        ' clickable "Open menu" [e25]',
        ' textbox "Email" placeholder="you@example.com" [e26]',
        ' checkbox "Remember me" [checked] [e27]',
        ' button "Sign in" [disabled] [e28]',
        ' combobox "Plan" = "Free" [e29]',
    ]


def test_interactive_keeps_controls_under_their_sections():
    lines = compact.render_lines(SAMPLE, "interactive")
    assert "Read the" not in "\n".join(lines)
    assert " [guide](e16)" in lines and ' h1 "Welcome" [e14]' in lines
    assert "  Plan Pro 10 USD" not in lines
    alert = '- alert [ref=e1]:\n  - paragraph [ref=e2]: Wrong password\n- button "Retry" [ref=e3]\n'
    assert compact.render_lines(alert, "interactive") == [
        "alert [e1]",
        " Wrong password",
        'button "Retry" [e3]',
    ]


def test_full_mode_is_the_tree_as_is():
    assert compact.render_lines(SAMPLE, "full") == SAMPLE.splitlines()


def test_quoted_names_and_values_are_unescaped():
    aria = """- 'link "Steller''s cow" [ref=e1] [cursor=pointer]':
  - /url: /cow
- text: "|"
- button "Say \\"hi\\"" [ref=e2]
"""
    assert compact.render_lines(aria, "compact") == [
        "[Steller's cow](e1)",
        "|",
        'button "Say \\"hi\\"" [e2]',
    ]


def test_find_returns_matches_with_their_sections():
    lines = compact.render_lines(SAMPLE, "compact")
    assert compact.find(lines, "blog") == [
        "banner [e2]",
        ' navigation "Main" [e7]',
        "  [Blog](e12)",
    ]
    assert compact.find(lines, "nothing here") == []


def test_changes_mark_added_and_removed_lines():
    old = ["main [e1]", ' button "Open" [e2]', " Hello"]
    new = ["main [e1]", " Hello", ' dialog "Sign in" [e3]', '  textbox "Email" [e4]']
    out, added, removed = compact.changes(old, new)
    assert (added, removed) == (2, 1)
    assert out == [
        "  main [e1]",
        '-  button "Open" [e2]',
        '+  dialog "Sign in" [e3]',
        '+   textbox "Email" [e4]',
    ]
    assert compact.changes(new, new) == ([], 0, 0)


def test_paging_stops_on_line_boundaries():
    lines = ["a" * 10, "b" * 10, "c" * 10]
    assert compact.page(lines, 0, 25) == ("a" * 10 + "\n" + "b" * 10, 2)
    assert compact.page(lines, 2, 25) == ("c" * 10, None)
    assert compact.page(["x" * 50], 0, 20) == ("x" * 20, None)
