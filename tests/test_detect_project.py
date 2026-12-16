"""Regression tests for domain detection (issue #2).

Every behavioural test runs against both shipped copies of the detector: the root
one used by install.sh and the one bundled with the project-intelligence skill.
"""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Dict, Tuple

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_ROOT = REPO_ROOT / "skills" / "project-intelligence"
COPIES = {"root": REPO_ROOT, "skill": SKILL_ROOT}
SOCIAL_AGENTS = {
    "feed_agent",
    "moderation_agent",
    "recommendation_agent",
    "notification_agent",
}
# orchestrate.py merges the blueprint of any secondary domain above this score.
BLUEPRINT_THRESHOLD = 0.35

# An ordinary expense app. Its file names and dependencies contain generic words
# (postgres, shared, FeedbackForm, ApprovalHistory) that resemble social keywords.
EXPENSE_APP = {
    "README.md": (
        "# Expense approval app\n"
        "Employees submit expenses with receipts. Approvers review each "
        "reimbursement against budgets and policy.\n"
    ),
    "package.json": json.dumps(
        {
            "name": "expense-approval-app",
            "dependencies": {"react": "18", "drizzle-orm": "1", "postgres": "3"},
            "devDependencies": {"postcss": "8", "typescript": "5"},
        },
        indent=2,
    ),
    "postcss.config.js": "",
    "shared/types.ts": "",
    "src/pages/ExpenseList.tsx": "",
    "src/pages/ApprovalQueue.tsx": "",
    "src/pages/ApprovalHistory.tsx": "",
    "src/pages/BudgetDashboard.tsx": "",
    "src/pages/ProfilePage.tsx": "",
    "src/components/ReceiptUpload.tsx": "",
    "src/components/NotificationBell.tsx": "",
    "src/components/CommentThread.tsx": "",
    "src/components/FeedbackForm.tsx": "",
    "src/components/ErrorMessage.tsx": "",
    "server/routers/reimbursements.ts": "",
}

# One representative project per domain that existed before issue #2.
EXISTING_DOMAINS = {
    "ecommerce": "Online store: product catalog, cart, checkout, SKU inventory, "
    "shipping and discounts.",
    "fintech": "Trading bot: Binance strategy, backtest, PnL, drawdown, positions, "
    "risk signals and portfolio balance.",
    "healthtech": "Patient portal: medical appointments, prescriptions, diagnosis, "
    "clinical notes, EHR, HIPAA and insurance claims.",
    "edtech": "Learning platform: courses, lessons, quizzes, students, instructors, "
    "enrollment and certificates.",
    "saas": "Multi-tenant subscription billing: tenants, plans, tiers, seats, quotas, "
    "workspaces and organizations.",
    "social": "Post to your feed, follow friends, like and comment on stories, and "
    "share reels on your timeline.",
    "marketplace": "Sellers create listings, buyers place bids, with escrow, "
    "commission, ratings, reviews and disputes.",
    "crm": "Sales pipeline: leads, deals, opportunities, prospects, contacts and "
    "accounts.",
    "chatbot": "Chatbot with NLP and NLU: intents, entities, utterances, dialogs, "
    "conversations and fallback.",
    "ai_agent": "Autonomous LLM agents: RAG retrieval, embeddings, vectors, prompts, "
    "reasoning, planning and memory.",
    "analytics": "KPIs, metrics, charts, cohorts, retention, visualization, ETL into "
    "a warehouse with dimensions and measures.",
    "devtools": "CLI and SDK: code generators, scaffold, formatter, lint plugins, "
    "extensions and a package registry.",
    "content": "CMS blog: articles, authors, editors, drafts, editorial flow, slugs, "
    "SEO, markdown and publish.",
    "iot": "Sensors and devices send telemetry over MQTT through gateways; firmware "
    "OTA, actuators and Zigbee.",
    "gaming": "Multiplayer game: players, lobby, quests, NPCs, leaderboard, "
    "achievements and spawn points.",
    "hr": "Employees, payroll, leave, recruitment, applicants, interviews, salary, "
    "attendance and timesheets.",
    "logistics": "Shipments, carriers, dispatch, delivery routes, fleet tracking, "
    "pickups and manifests.",
    "real_estate": "Rental properties: leases, mortgages, inspections, MLS, sqft and "
    "appraisals.",
    "legal": "Contracts, clauses, litigation, NDAs, filings, depositions, arbitration "
    "and statutes.",
    "marketing": "Campaigns, audiences, segments, conversions, impressions, "
    "attribution, CTAs and landing funnels.",
    "web3": "Blockchain DAO: NFTs, DeFi, mint, stake, swap tokens, MetaMask wallet, "
    "EVM and Solidity.",
    "api_platform": "OpenAPI and Swagger documentation, throttle, deprecation, "
    "versioning, metered endpoints and SDKs.",
}


def _load_detector(base: Path, name: str) -> ModuleType:
    path = base / "scripts" / "detect_project.py"
    spec = importlib.util.spec_from_file_location(f"detect_project_{name}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_project(root: Path, files: Dict[str, str]) -> Path:
    for relative_path, content in files.items():
        target = root / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


def _run_orchestrator(base: Path, project: Path) -> dict:
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            str(base / "scripts" / "orchestrate.py"),
            str(project),
            "--profile",
        ],
        capture_output=True,
        check=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    return json.loads(result.stdout)


@pytest.fixture(params=sorted(COPIES))
def copy_root(request: pytest.FixtureRequest) -> Path:
    return COPIES[request.param]


@pytest.fixture
def scan(copy_root: Path, tmp_path: Path):
    """Return a function that scans a project and returns (result, raw scores)."""
    detector = _load_detector(copy_root, copy_root.name.replace("-", "_"))

    def _scan(files: Dict[str, str]):
        project = _write_project(tmp_path / "project", files)
        fingerprinter = detector.ProjectFingerprinter(str(project))
        return fingerprinter.scan(), fingerprinter.detected_domains

    return _scan


class TestExpenseManagement:
    def test_expense_app_is_not_social(self, scan) -> None:
        result, scores = scan(EXPENSE_APP)

        assert result["domain"] == "expense_management"
        assert scores.get("social", 0) <= BLUEPRINT_THRESHOLD

    @pytest.mark.parametrize(
        "path",
        [
            "src/CostCenter.tsx",
            "src/cost_center.py",
            "src/cost-centers.ts",
            "src/ExpenseList.tsx",
            "src/expenses.py",
        ],
    )
    def test_naming_styles_and_plurals_match(self, scan, path: str) -> None:
        # The other files show a workflow, but only `path` names a money subject.
        _, scores = scan(
            {path: "", "src/ApproverQueue.tsx": "", "src/ReceiptUpload.tsx": ""}
        )

        assert scores.get("expense_management", 0) > 0

    def test_workflow_without_money_subject_is_not_expense(self, scan) -> None:
        _, scores = scan({"src/ApproverQueue.tsx": "", "src/ReceiptUpload.tsx": ""})

        assert scores.get("expense_management", 0) == 0

    def test_code_managers_are_not_workflow_evidence(self, scan) -> None:
        _, scores = scan(
            {"src/Expense.ts": "", "src/Receipt.ts": "", "src/StateManager.ts": ""}
        )

        assert scores.get("expense_management", 0) == 0

    def test_spending_alone_is_not_expense(self, scan) -> None:
        _, scores = scan({"src/Spending.tsx": ""})

        assert scores.get("expense_management", 0) == 0

    def test_shared_finance_words_alone_are_not_expense(self, scan) -> None:
        _, scores = scan(
            {
                "README.md": "Insurance claims: policy approval, audit, compliance, "
                "rejected claims and finance department."
            }
        )

        assert scores.get("expense_management", 0) == 0

    def test_expense_outranks_heavy_devtools_signals(self, scan) -> None:
        result, _ = scan(
            {
                "README.md": "Employee expense receipts and reimbursement.",
                "tools/cli.py": "",
                "tools/sdk.py": "",
                "tools/plugin.py": "",
                "tools/generator.py": "",
                "tools/scaffold.py": "",
                "tools/formatter.py": "",
            }
        )

        assert result["domain"] == "expense_management"


class TestSocialFalsePositives:
    @pytest.mark.parametrize(
        "path",
        [
            "db/postgres.ts",
            "postcss.config.js",
            "shared/types.ts",
            "src/FeedbackForm.tsx",
            "src/ApprovalHistory.tsx",
        ],
    )
    def test_embedded_keywords_do_not_match(self, scan, path: str) -> None:
        _, scores = scan({path: ""})

        assert scores.get("social", 0) == 0

    def test_generic_ui_words_are_not_social(self, scan) -> None:
        _, scores = scan(
            {
                "src/ProfilePage.tsx": "",
                "src/CommentThread.tsx": "",
                "src/NotificationBell.tsx": "",
                "src/Message.tsx": "",
                "src/ShareButton.tsx": "",
            }
        )

        assert scores.get("social", 0) <= BLUEPRINT_THRESHOLD

    def test_ordinary_readme_wording_is_not_social(self, scan) -> None:
        _, scores = scan(
            {
                "README.md": "Follow these steps to run the API with tools like "
                "Docker. Send a POST request, then read the response message."
            }
        )

        assert scores.get("social", 0) == 0

    def test_infrastructure_alone_is_not_a_domain(self, scan) -> None:
        result, scores = scan({".env": "ELASTIC_URL=x\nREDIS_URL=x\n"})

        assert scores.get("social", 0) == 0
        assert result["domain"] == "generic"

    def test_social_words_in_source_code_are_ignored(self, scan) -> None:
        _, scores = scan(
            {"src/api.ts": "// comment: follow the feed timeline\napp.post('/x')\n"}
        )

        assert scores.get("social", 0) == 0

    def test_social_app_named_by_followers_is_social(self, scan) -> None:
        result, _ = scan(
            {
                "src/FollowersList.tsx": "",
                "src/NewsFeed.tsx": "",
                "src/PostCard.tsx": "",
                "src/LikeButton.tsx": "",
            }
        )

        assert result["domain"] == "social"


def _names(*names: str) -> Dict[str, str]:
    return {f"src/{name}.tsx": "" for name in names}


SOCIAL_PROJECTS = {
    "small_app_files": _names("Posts", "Likes", "Comments", "Profile", "Feed"),
    "small_app_components": _names("PostCard", "LikeButton", "Profile", "Feed"),
    "small_app_readme": {
        "README.md": "A small app with posts, likes, comments, profiles and a feed."
    },
    "network_files": _names("Feed", "Follow", "Timeline"),
    "forum": {
        **_names(
            "Post", "Feed", "CommentThread", "ProfilePage", "Story", "MessageList"
        ),
        "README.md": "A forum with posts, comments and stories.",
    },
    "forum_readme": {
        "README.md": "Members have a profile, share posts in a feed and comment on "
        "them."
    },
    "network_readme": {
        "README.md": "Follow people and see their posts in your feed and timeline."
    },
}

NOT_SOCIAL_PROJECTS = {
    "expense_incidental_readme": {
        **EXPENSE_APP,
        "README.md": "# Expense approvals\nFollow these steps. Comment on an expense, "
        "share receipts, post updates, and follow up from the activity feed. Works "
        "with tools like Slack. Approvers get a message and a notification.\n",
    },
    "expense_activity_feed": {
        **EXPENSE_APP,
        "README.md": "# Expense approvals\nFollow these steps to install.\n",
        "src/ActivityFeed.tsx": "",
        "src/ApprovalTimeline.tsx": "",
    },
    "api_project": {
        "README.md": "# Orders API\nSend a POST request to create shared resources. "
        "Follow the examples, or use tools like Postman. Errors return a message.\n",
        "src/shared/resources.ts": "",
        "src/routes/post.ts": "",
        "src/middleware/share.ts": "",
    },
    "blog_with_rss": {
        "README.md": "A blog with articles, authors, drafts, slugs and markdown.",
        "content/posts/hello.md": "",
        "src/feed.xml.ts": "",
    },
    "blog_with_comments": {
        "README.md": "A blog with articles, authors, drafts, slugs and markdown.",
        "content/posts/hello.md": "",
        "src/feed.xml.ts": "",
        "src/Comments.tsx": "",
    },
    "blog_with_storybook": {
        "content/posts/hello.md": "",
        "src/feed.xml.ts": "",
        "src/Button.stories.tsx": "",
    },
}

EXPENSE_PROJECTS = {
    "reimbursement": "Employees request a reimbursement and attach receipts. "
    "Approvers accept or reject it before payroll.",
    "accounts_payable": "Accounts payable: capture each invoice, route it for "
    "approval and pay suppliers.",
    "invoice_cost_centre": "Match every invoice to a cost centre, with a budget and "
    "an approver per department.",
    "spending": "Track employee spending by cost center, with budgets and approval.",
    "reimbursement_manager_approval": "Submit reimbursement requests with receipts "
    "for manager approval.",
}

NOT_EXPENSE_PROJECTS = {
    "insurance": "Insurance claims: policyholders submit a claim for reimbursement. "
    "Policy checks, approval, audit, compliance and rejected claims.",
    "insurance_receipts": "Medical insurance claims: patients upload receipts for "
    "reimbursement, subject to policy approval.",
    "audit": "Audit management: audit plans, findings, compliance, policy, evidence "
    "and department sign-off with approval.",
    "spending_audit": "Public audit tool: audits government spending and invoices for "
    "compliance, policy and finance departments.",
    "insurance_medical_expenses": "Insurance claims for medical expenses: claim, "
    "policy, approval and audit.",
    "audit_expenses": "Internal audit tool covering expenses, compliance, policy and "
    "finance.",
    "cloud_cost": "Kubernetes cost monitor: cloud spend per cost centre, metrics and "
    "dashboards.",
    "cloud_cost_budgets": "Cloud cost monitor: spend per cost center with budgets "
    "and alerts.",
    # Nobody submits or approves anything, so approval agents would not fit.
    "personal_tracker": "Personal expense tracker with receipts and a monthly budget.",
    # Without people or receipts this reads the same as a cloud-cost tool.
    "ambiguous_spending": "Track team spending by cost center, with budgets and "
    "approval.",
    "invoicing": "Create an invoice, send it to a customer and track payments.",
}


class TestClassificationTradeOffs:
    """Both sides of the social and expense rules: recall and false positives."""

    @pytest.mark.parametrize("name", sorted(SOCIAL_PROJECTS))
    def test_social_projects_are_social(self, scan, name: str) -> None:
        result, _ = scan(SOCIAL_PROJECTS[name])

        assert result["domain"] == "social"

    @pytest.mark.parametrize("name", sorted(NOT_SOCIAL_PROJECTS))
    def test_incidental_social_words_are_not_social(self, scan, name: str) -> None:
        _, scores = scan(NOT_SOCIAL_PROJECTS[name])

        assert scores.get("social", 0) <= BLUEPRINT_THRESHOLD

    @pytest.mark.parametrize("name", sorted(EXPENSE_PROJECTS))
    def test_expense_vocabulary_is_recognized(self, scan, name: str) -> None:
        result, _ = scan({"README.md": EXPENSE_PROJECTS[name]})

        assert result["domain"] == "expense_management"

    @pytest.mark.parametrize("name", sorted(NOT_EXPENSE_PROJECTS))
    def test_neighbouring_domains_are_not_expense(self, scan, name: str) -> None:
        result, scores = scan({"README.md": NOT_EXPENSE_PROJECTS[name]})

        assert result["domain"] != "expense_management"
        assert scores.get("expense_management", 0) <= BLUEPRINT_THRESHOLD


EXPENSE_AGENTS = {
    "approval_workflow_agent",
    "expense_policy_agent",
    "budget_agent",
    "audit_trail_agent",
}

# The installer writes one agent file per entry in the orchestrator profile, so these
# tests check the profile's blueprints and agents as well as the classification.
INSTALLS_EXPENSE_AGENTS = {
    "reimbursement": {"README.md": EXPENSE_PROJECTS["reimbursement"]},
    "manager_approval": {
        "README.md": EXPENSE_PROJECTS["reimbursement_manager_approval"]
    },
    "accounts_payable": {"README.md": EXPENSE_PROJECTS["accounts_payable"]},
    "employee_spending": {
        "README.md": "Employees spend within budgets and finance approves exceptions."
    },
    "file_names_only": _names(
        "ExpenseForm", "ExpenseList", "ReceiptUpload", "ApprovalQueue"
    ),
}

INSTALLS_NO_EXPENSE_AGENTS = {
    "employer_health_plan": {
        "README.md": "Employee health insurance: claims for medical expenses, "
        "reimbursement and approval."
    },
    "patient_claims": {
        "README.md": "Patients claim medical expenses, upload receipts and get a "
        "reimbursement after insurance approval."
    },
    "clinic": {
        "README.md": "Clinic portal: patients, appointments, prescriptions, medical "
        "invoices and insurance claims."
    },
    "cloud_finops": {
        "README.md": "FinOps: cloud spend per cost center, budgets, forecasts and "
        "approval of new resources."
    },
    "cloud_files": _names("CloudSpend", "CostCenterReport", "BudgetAlerts"),
    "package_manager": {
        "README.md": "Dashboard of expenses and budgets. Install it with your package "
        "manager."
    },
}


class TestBlueprintSelection:
    @pytest.mark.parametrize("name", sorted(INSTALLS_EXPENSE_AGENTS))
    def test_expense_workflows_get_expense_agents(
        self, copy_root: Path, tmp_path: Path, name: str
    ) -> None:
        project = _write_project(tmp_path, INSTALLS_EXPENSE_AGENTS[name])

        profile = _run_orchestrator(copy_root, project)

        assert profile["fingerprint"]["domain"] == "expense_management"
        assert profile["blueprints_matched"][0] == "expense_management"
        assert EXPENSE_AGENTS <= {agent["name"] for agent in profile["agents"]}

    @pytest.mark.parametrize("name", sorted(INSTALLS_NO_EXPENSE_AGENTS))
    def test_other_projects_get_no_expense_agents(
        self, copy_root: Path, tmp_path: Path, name: str
    ) -> None:
        project = _write_project(tmp_path, INSTALLS_NO_EXPENSE_AGENTS[name])

        profile = _run_orchestrator(copy_root, project)

        fingerprint = profile["fingerprint"]
        secondary = {domain["name"] for domain in fingerprint["secondary_domains"]}
        assert fingerprint["domain"] != "expense_management"
        assert "expense_management" not in secondary
        assert "expense_management" not in profile["blueprints_matched"]
        assert not EXPENSE_AGENTS & {agent["name"] for agent in profile["agents"]}

    def test_employer_health_plan_stays_healthtech(
        self, copy_root: Path, tmp_path: Path
    ) -> None:
        files = INSTALLS_NO_EXPENSE_AGENTS["employer_health_plan"]

        profile = _run_orchestrator(copy_root, _write_project(tmp_path, files))

        assert profile["fingerprint"]["domain"] == "healthtech"


# In each project the manager wording is the only sign of who approves the money.
MANAGER_WORDING = {
    "manager_approval": {
        "README.md": "Reimbursement requests with receipts need manager approval."
    },
    "manager_approve": {
        "README.md": "A manager approves each reimbursement and its receipts."
    },
    "managers_approve": {
        "README.md": "Managers approve each reimbursement and its receipts."
    },
    "line_manager": {
        "README.md": "Send reimbursement receipts to your line manager."
    },
    # A manager_approval file is left out: "approval" alone counts in file names.
    "manager_approve_file": _names("Reimbursement", "Receipt", "manager_approve"),
    "managers_approve_file": _names("Reimbursement", "Receipt", "managers_approve"),
    "line_manager_file": _names("Reimbursement", "Receipt", "line_manager"),
}
REVIEWED_BY_MANAGERS = {
    "README.md": "Team expenses with receipts, reviewed by managers."
}
CLOUD_COST_WITH_APPROVALS = _names(
    "CloudSpend", "CostCenterReport", "BudgetAlerts", "ApprovalQueue"
)


class TestManagerWording:
    @pytest.mark.parametrize("name", sorted(MANAGER_WORDING))
    def test_manager_expressions_are_recognized(
        self, copy_root: Path, tmp_path: Path, name: str
    ) -> None:
        project = _write_project(tmp_path, MANAGER_WORDING[name])

        profile = _run_orchestrator(copy_root, project)

        assert profile["fingerprint"]["domain"] == "expense_management"
        assert profile["blueprints_matched"] == ["expense_management"]

    def test_same_project_without_manager_is_not_expense(self, scan) -> None:
        _, scores = scan({"README.md": "Reimbursement requests with receipts."})

        assert scores.get("expense_management", 0) == 0


class TestKnownLimitations:
    """Wrong results we accept for now; each test asserts the correct behaviour.

    Strict xfail makes the suite fail once the detector handles a case, as a
    reminder to turn it into a normal test.
    """

    @pytest.mark.xfail(
        strict=True,
        raises=AssertionError,
        reason='"reviewed by managers" is not recognized as approval wording',
    )
    def test_reviewed_by_managers_is_expense(
        self, copy_root: Path, tmp_path: Path
    ) -> None:
        project = _write_project(tmp_path, REVIEWED_BY_MANAGERS)

        profile = _run_orchestrator(copy_root, project)

        assert profile["fingerprint"]["domain"] == "expense_management"

    @pytest.mark.xfail(
        strict=True,
        raises=AssertionError,
        reason="cloud spend, budget and approval files look like an expense workflow",
    )
    def test_cloud_cost_with_approvals_is_not_expense(
        self, copy_root: Path, tmp_path: Path
    ) -> None:
        project = _write_project(tmp_path, CLOUD_COST_WITH_APPROVALS)

        profile = _run_orchestrator(copy_root, project)

        assert "expense_management" not in profile["blueprints_matched"]


# Forms of a keyword that are not plain plurals.
WORD_VARIANTS = [
    ("healthcare", "healthtech"),
    ("published", "content"),
    ("publishing", "content"),
    ("blogging", "content"),
    ("linter", "devtools"),
    ("scaffolding", "devtools"),
    ("minting", "web3"),
    ("staking", "web3"),
    ("backtesting", "fintech"),
    ("bidding", "marketplace"),
    ("conversational", "chatbot"),
    ("agentic", "ai_agent"),
    ("reporting", "analytics"),
    ("gameplay", "gaming"),
    ("dispatching", "logistics"),
    ("segmentation", "marketing"),
    ("throttling", "api_platform"),
]


@pytest.mark.parametrize(("text", "domain"), WORD_VARIANTS)
def test_word_variants_still_match(scan, text: str, domain: str) -> None:
    _, scores = scan({"README.md": text})

    assert scores.get(domain, 0) > 0


@pytest.mark.parametrize(
    ("path", "domain"),
    [(".eslintrc.json", "devtools"), ("src/router.ts", "logistics")],
)
def test_common_tooling_names_are_not_domains(scan, path: str, domain: str) -> None:
    _, scores = scan({path: ""})

    assert scores.get(domain, 0) == 0


@pytest.mark.parametrize(
    ("names", "prose", "domain"),
    [
        (
            ("Feed", "Timeline", "Friends"),
            "Follow these steps. Send a POST request with tools like Docker.",
            "social",
        ),
        (
            ("Expense", "Receipt", "Employee"),
            "Deploys need approval.",
            "expense_management",
        ),
    ],
)
def test_ambiguous_prose_does_not_raise_score(
    scan, names: Tuple[str, ...], prose: str, domain: str
) -> None:
    files = _names(*names)

    _, neutral = scan({**files, "README.md": "An app."})
    _, ambiguous = scan({**files, "README.md": prose})

    assert ambiguous[domain] == neutral[domain]


def test_ambiguous_prose_does_not_install_expense_agents(
    copy_root: Path, tmp_path: Path
) -> None:
    project = _write_project(
        tmp_path,
        {
            **_names(
                "Employee", "LeaveRequests", "Attendance", "Salary", "Expense", "Receipt"
            ),
            "README.md": "Deploys need approval.",
        },
    )

    profile = _run_orchestrator(copy_root, project)

    assert profile["fingerprint"]["domain"] == "hr"
    assert "expense_management" not in profile["blueprints_matched"]


class TestSocialRuleBoundaries:
    """Accepted results at the edges of the forum rule."""

    def test_forum_without_feed_is_generic(self, scan) -> None:
        # Without a feed or timeline, these names fit any app with user content.
        result, scores = scan(_names("Thread", "Post", "Comment", "Profile", "Vote"))

        assert result["domain"] == "generic"
        assert scores.get("social", 0) == 0

    def test_blog_with_profiles_has_social_as_secondary(self, scan) -> None:
        # Posts, a feed, comments and profiles are also what identifies a forum.
        result, _ = scan(
            {
                "README.md": "A blog with articles, authors and drafts.",
                "content/posts/hello.md": "",
                "src/feed.xml.ts": "",
                **_names("Comments", "ProfilePage"),
            }
        )

        secondary = {domain["name"] for domain in result["secondary_domains"]}
        assert result["domain"] == "content"
        assert "social" in secondary

    def test_expense_app_with_comments_and_feed_is_not_social(self, scan) -> None:
        # EXPENSE_APP already has comments and profiles, but no posts.
        result, scores = scan({**EXPENSE_APP, "src/ActivityFeed.tsx": ""})

        assert result["domain"] == "expense_management"
        assert scores.get("social", 0) == 0


def test_trading_project_keeps_fintech_blueprint(
    copy_root: Path, tmp_path: Path
) -> None:
    files = (
        "trading/binance_client.py",
        "trading/backtester.py",
        "trading/portfolio.py",
        "trading/signals.py",
        "trading/positions.py",
        "data/ohlcv.py",
    )
    project = _write_project(tmp_path, {name: "" for name in files})

    profile = _run_orchestrator(copy_root, project)

    assert profile["fingerprint"]["domain"] == "fintech"
    assert profile["blueprints_matched"] == ["fintech"]


@pytest.mark.parametrize("domain", sorted(EXISTING_DOMAINS))
def test_existing_domains_are_preserved(scan, domain: str) -> None:
    result, _ = scan({"README.md": EXISTING_DOMAINS[domain]})

    assert result["domain"] == domain


@pytest.mark.parametrize(
    ("text", "domain"),
    [
        ("OpenAPI", "api_platform"),
        ("WooCommerce", "ecommerce"),
        ("DeFi", "web3"),
        ("MetaMask", "web3"),
        ("NFTs", "web3"),
        ("KYCCheck", "fintech"),
    ],
)
def test_mixed_case_names_still_match(scan, text: str, domain: str) -> None:
    _, scores = scan({"README.md": text})

    assert scores.get(domain, 0) > 0


def test_orchestrator_selects_expense_blueprint(
    copy_root: Path, tmp_path: Path
) -> None:
    profile = _run_orchestrator(copy_root, _write_project(tmp_path, EXPENSE_APP))

    assert profile["blueprints_matched"][0] == "expense_management"
    assert "social" not in profile["blueprints_matched"]
    agents = {agent["name"] for agent in profile["agents"]}
    assert agents
    assert not agents & SOCIAL_AGENTS


def test_orchestrator_keeps_social_blueprint(copy_root: Path, tmp_path: Path) -> None:
    project = _write_project(tmp_path, {"README.md": EXISTING_DOMAINS["social"]})

    profile = _run_orchestrator(copy_root, project)

    assert profile["blueprints_matched"][0] == "social"
    assert SOCIAL_AGENTS <= {agent["name"] for agent in profile["agents"]}


@pytest.mark.parametrize(
    "relative_path",
    [
        "scripts/detect_project.py",
        "scripts/orchestrate.py",
        "blueprints/ecosystems.json",
    ],
)
def test_skill_copy_matches_root(relative_path: str) -> None:
    root_text = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
    skill_text = (SKILL_ROOT / relative_path).read_text(encoding="utf-8")

    # Compare as a bool: a full diff of these files would swamp the test output.
    assert (root_text == skill_text) is True, f"{relative_path} copies differ"
