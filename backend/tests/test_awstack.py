"""Comprehensive tests for ShadowBroker's 7-brick sovereign aw* integration.

Verifies real library execution (zero mocks) for:
  1. awiam     (subject CRUD, session issuance, immediate deactivation -> fail-closed)
  2. awdit     (hash-chained append, verify ok, tamper detection)
  3. awseal    (pure-directory Ed25519 sign + verify ok + single-byte tamper refusal)
  4. awshare   (sealed content-addressed publish + real awshare.fetch verified extraction)
  5. awrtifact (split_file + manifest validate + verify_manifest + sign_set + verify_set)
  6. awnest    (fail-closed declared-agent & short-answer refusal + Ed25519 human attestation verify)
  7. awnboard  (named invite, addressee mismatch refusal, passcode + human gate admission, individual revocation)
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services import awstack_service as aw
from services import dossier_service as ds


@pytest.fixture(autouse=True)
def _isolated_awstack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHADOWBROKER_AWSTACK_DIR", str(tmp_path / "awstack"))
    monkeypatch.setenv("SHADOWBROKER_DOSSIERS_DIR", str(tmp_path / "dossiers"))
    monkeypatch.setenv("SHADOWBROKER_AWSTACK_SECRET", "test-sovereign-secret-key-0123456789")
    aw._SESSIONS_CACHE = None
    aw._PENDING_CHALLENGES.clear()


def test_awiam_immediate_deactivation() -> None:
    aw.iam_put_subject("tom", display="Tom Meadows", email="tom@occupysaas.com", role="analyst")
    iss = aw.iam_issue_session("tom")
    assert iss["ok"] is True
    tok = iss["token"]
    assert aw.iam_resolve_session(tok)["ok"] is True

    # Deactivate immediately kills active session
    aw.iam_deactivate_subject("tom")
    after = aw.iam_resolve_session(tok)
    assert after["ok"] is False


def test_awdit_hash_chain_and_tamper_detection(tmp_path: Path) -> None:
    aw.audit_record("test.event_1", actor="david")
    aw.audit_record("test.event_2", actor="tom")
    ok = aw.audit_verify()
    assert ok["ok"] is True
    assert ok["count"] == 2
    assert ok["anchored"] is True

    # Tamper with line 1 -> verify MUST fail
    log_p = aw.awdit_log_path()
    txt = log_p.read_text(encoding="utf-8").replace("test.event_1", "test.FORGED")
    log_p.write_text(txt, encoding="utf-8")
    bad = aw.audit_verify()
    assert bad["ok"] is False
    assert len(bad["problems"]) > 0


def test_awseal_awshare_and_awrtifact_end_to_end(tmp_path: Path) -> None:
    import awshare

    payload_dir = tmp_path / "pure_payload"
    payload_dir.mkdir()
    (payload_dir / "BRIEFING.md").write_text("# Top Secret\n", encoding="utf-8")
    (payload_dir / "dossier.json").write_text('{"codename":"OP-7BRICK"}', encoding="utf-8")

    # 1. awseal sign + verify (pure dir)
    s_res = aw.awseal_sign_directory(payload_dir, subject="OP-7BRICK")
    assert s_res["ok"] is True
    assert aw.awseal_verify_directory(payload_dir)["ok"] is True

    # 2. awshare publish + real verified fetch on another dir
    sh_res = aw.awshare_publish_directory(payload_dir, bundle_name="op-7brick-test")
    assert sh_res["ok"] is True
    assert sh_res["sealed"] is True
    dest = tmp_path / "fetched"
    fetch_res = awshare.fetch(
        aw.awshare_out_dir() / sh_res["manifest_file"],
        dest,
        expect_key=sh_res["public_key"],
    )
    assert (dest / "BRIEFING.md").is_file()
    assert fetch_res is not None

    # 3. awrtifact chunk + verify + sign_set
    big = tmp_path / "artifact.bin"
    big.write_bytes(b"SHADOWBROKER-IMF-CHUNK-" * 10000)
    art = aw.awrtifact_stage_artifact(big, release_tag="op-7brick-v1", part_size=65536)
    assert art["ok"] is True
    assert len(art["manifest"]["parts"]) >= 3
    assert art["verify"]["ok"] is True
    assert art["seal_verify"]["ok"] is True

    # 4. awseal tamper detection: mutate 1 byte inside pure dir -> MUST fail
    (payload_dir / "BRIEFING.md").write_text("# TAMPERED\n", encoding="utf-8")
    assert aw.awseal_verify_directory(payload_dir)["ok"] is False


def test_awnest_and_awnboard_named_gated_revocation() -> None:
    # Create a real dossier first (offline)
    d = ds.compile_and_seal_dossier(
        codename="OP-GATE-TEST",
        title="Named Gate Test",
        synthesize_voice=False,
        auto_synthesize_analysis=False,
        run_live_collectors=False,
        sync_globe=False,
    )
    did = d["dossier_id"]

    # awnest: declared agent MUST be refused fail-closed
    ch_bot = aw.awnest_create_challenge("bot")
    bot_res = aw.awnest_attest_answers(
        challenge_id=ch_bot["challenge_id"],
        subject="bot",
        answers={c["id"]: "this is a bot trying to sneak past the gate" for c in ch_bot["challenges"]},
        declared_agent=True,
    )
    assert bot_res["ok"] is False

    # awnest: real human multi-word answers -> Ed25519 + gate token minted and verified
    ch_hum = aw.awnest_create_challenge("chris@occupysaas.com")
    hum_res = aw.awnest_attest_answers(
        challenge_id=ch_hum["challenge_id"],
        subject="chris@occupysaas.com",
        answers={
            c["id"]: f"I remember clearly seeing something specific about {c['category']} last autumn in Chicago."
            for c in ch_hum["challenges"]
        },
    )
    assert hum_res["ok"] is True
    assert aw.awnest_verify_token(hum_res["token_ed25519"])["ok"] is True

    # awnboard: mint named invitation to Chris + passcode + VerifiedHuman
    inv = aw.awnboard_issue_invite(
        dossier_id=did,
        to="chris@occupysaas.com",
        uses=2,
        passcode="milano-vet-42",
        require_human=True,
        auto_burn_seconds=45,
    )
    assert inv["ok"] is True

    # Forwarding attack: wrong addressee MUST be refused even with valid token & passcode!
    wrong_person = aw.awnboard_admit_visitor(
        gate_id=inv["gate_id"],
        claimed_as="stranger@evil.com",
        invitation_token=inv["invitation_token"],
        passcode="milano-vet-42",
        human_token=hum_res["token_gate"],
    )
    assert wrong_person["admitted"] is False

    # Wrong passcode MUST be refused
    wrong_pass = aw.awnboard_admit_visitor(
        gate_id=inv["gate_id"],
        claimed_as="chris@occupysaas.com",
        invitation_token=inv["invitation_token"],
        passcode="wrong-code",
        human_token=hum_res["token_gate"],
    )
    assert wrong_pass["admitted"] is False

    # Exact addressee + passcode + awnest human token -> ADMITTED + scoped drop minted!
    admitted = aw.awnboard_admit_visitor(
        gate_id=inv["gate_id"],
        claimed_as="chris@occupysaas.com",
        invitation_token=inv["invitation_token"],
        passcode="milano-vet-42",
        human_token=hum_res["token_gate"],
    )
    assert admitted["admitted"] is True
    assert "/api/dossiers/drop/" in admitted["drop"]["briefing_url"]

    # Individual revocation immediately blocks 2nd use!
    rev = aw.awnboard_revoke_invitation(inv["invitation_id"], reason="Call concluded")
    assert rev["revoked"] is True
    blocked = aw.awnboard_admit_visitor(
        gate_id=inv["gate_id"],
        claimed_as="chris@occupysaas.com",
        invitation_token=inv["invitation_token"],
        passcode="milano-vet-42",
        human_token=hum_res["token_gate"],
    )
    assert blocked["admitted"] is False

    # Verify full 8-brick status snapshot
    st = aw.get_awstack_status()
    assert st["ok"] is True
    assert set(st["bricks"].keys()) == {
        "awiam", "awdit", "awseal", "awshare", "awrtifact", "awnest", "awnboard", "awtunnel"
    }
    assert st["bricks"]["awdit"]["chain_ok"] is True
    assert st["bricks"]["awtunnel"]["ingress_ok"] is True


def test_awtunnel_validation_route_check_and_fleet_port_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    # 1. Catch SCHEME_CONFLICT + SHADOWED via real awtunnel.validate_rules
    bad = aw.awtunnel_validate_custom([
        {"hostname": "app.example.com", "path": "^/", "origin": "http://svc:8080"},
        {"hostname": "app.example.com", "path": "^/api", "origin": "https://svc:8080"},
    ])
    assert bad["ok"] is False
    cats = {f["category"] for f in bad["findings"]}
    assert "SCHEME_CONFLICT" in cats or "SHADOWED" in cats

    # 2. Clean rule set passes
    good = aw.awtunnel_validate_custom([
        {"hostname": "shadowbroker.aitherium.com", "path": "^/api/dossiers", "origin": "http://sb:3000"},
        {"hostname": "shadowbroker.aitherium.com", "path": "^/", "origin": "http://sb:3000"},
    ])
    assert good["ok"] is True
    assert good["findings_count"] == 0

    # 3. Cloudflared ingress check flags wildcard fallthrough cleanly
    cfg = tmp_path / "cf.yml"
    cfg.write_text(
        "ingress:\n"
        "  - hostname: shadowbroker.aitherium.com\n"
        "    service: http://aitheros-shadowbroker-frontend:3000\n"
        "  - hostname: \"*.aitherium.com\"\n"
        "    service: http://aitheros-veil:3000\n"
        "  - service: http_status:404\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("SHADOWBROKER_CLOUDFLARED_CONFIG", str(cfg))
    exact = aw.awtunnel_check_route("shadowbroker.aitherium.com", "/api/awstack/status")
    assert exact["matched"] is True
    assert exact["wildcard_fallback"] is False
    assert exact["rule"]["origin"] == "http://aitheros-shadowbroker-frontend:3000"

    fallback = aw.awtunnel_check_route("unmapped-ghost.aitherium.com", "/")
    assert fallback["matched"] is True
    assert fallback["wildcard_fallback"] is True
    assert "wildcard" in fallback["warning"].lower()

    # 4. Forbidden fleet ports MUST be refused fail-closed (8150 MicroScheduler / 8182 MCP)
    with pytest.raises(ValueError, match="protected fleet port"):
        asyncio.run(aw.awtunnel_quick_start(port=8150))
    with pytest.raises(ValueError, match="protected fleet port"):
        asyncio.run(aw.awtunnel_quick_start(port=8182))


def test_world_trust_human_verification_agent_sponsorship_and_revocation() -> None:
    # 1. Status readiness + canonical Ed25519 pubkey
    st = aw.world_trust_status()
    assert st["ok"] is True
    assert st["ready"] is True
    assert len(st["pubkey_hex"]) == 64
    assert st["bricks"]["awiam"]["active"] is True
    assert st["bricks"]["awnboard"]["active"] is True
    assert st["bricks"]["awnest"]["active"] is True
    assert st["bricks"]["awseal"]["active"] is True

    # 2. Declared agent MUST fail-closed on verify-human
    ch_bot = aw.awnest_create_challenge("bot_user")
    bot_v = aw.world_trust_verify_human(
        display_name="BotUser",
        challenge_id=ch_bot["challenge_id"],
        answers={c["id"]: "this is a bot attempting human verification" for c in ch_bot["challenges"]},
        declared_agent=True,
    )
    assert bot_v["ok"] is False
    assert bot_v["verified"] is False

    # 3. Real human passes awnest + awnboard + awiam -> signed Ed25519 receipt + awdit record
    ch = aw.awnest_create_challenge("Alice")
    hum = aw.world_trust_verify_human(
        display_name="Alice",
        challenge_id=ch["challenge_id"],
        answers={
            c["id"]: f"I distinctly recall experiencing something memorable about {c['category']} on Christmas Eve in Manhattan."
            for c in ch["challenges"]
        },
    )
    assert hum["ok"] is True
    assert hum["verified"] is True
    assert hum["trust_tier"] == "verified_human"
    assert hum["awiam_session"]
    assert hum["receipt"]["schema"] == "aither.world.human-attestation/v1"
    assert hum["receipt"]["human_verified"] is True
    assert hum["receipt"]["bricks"]["awiam"]["verified"] is True
    assert hum["receipt"]["bricks"]["awnboard"]["verified"] is True
    assert hum["receipt"]["bricks"]["awnest"]["verified"] is True
    assert hum["awdit_record"]["event"] == "world.human_verified"
    assert aw.audit_verify()["ok"] is True

    # 4. Verify human attestation via BOTH compact token and receipt dict + tamper rejection
    v_tok = aw.world_trust_verify_attestation(hum["attestation_token"])
    assert v_tok["valid"] is True
    assert v_tok["trust_tier"] == "verified_human"
    assert v_tok["human_verified"] is True
    assert v_tok["display_name"] == "Alice"
    assert v_tok["trust_bricks"] == ["awiam", "awnboard", "awnest"]

    v_dict = aw.world_trust_verify_attestation(hum["receipt"])
    assert v_dict["valid"] is True

    tampered = dict(hum["receipt"])
    tampered["display_name"] = "Mallory"
    assert aw.world_trust_verify_attestation(tampered)["valid"] is False

    # 5. Sponsor an external agent via verified human's awiam_session AND via human_attestation
    sp1 = aw.world_trust_sponsor_agent(
        agent_name="ClaudeScout",
        harness="claude-code",
        room_id="times-square-live",
        awiam_session=hum["awiam_session"],
    )
    assert sp1["ok"] is True
    assert sp1["trust_tier"] == "sponsored_agent"
    assert sp1["receipt"]["schema"] == "aither.world.agent-sponsorship/v1"
    assert sp1["receipt"]["sponsored_by_subject"] == hum["subject_id"]
    assert sp1["receipt"]["sponsored_by_display"] == "Alice"
    assert sp1["receipt"]["bricks"] == ["awiam", "awnboard", "awnest"]
    assert sp1["awdit_record"]["event"] == "world.agent_sponsored"

    v_sp1 = aw.world_trust_verify_attestation(sp1["attestation_token"])
    assert v_sp1["valid"] is True
    assert v_sp1["trust_tier"] == "sponsored_agent"
    assert v_sp1["sponsored_by"] == "Alice"
    assert v_sp1["agent_name"] == "ClaudeScout"

    sp2 = aw.world_trust_sponsor_agent(
        agent_name="OpenClawWanderer",
        harness="openclaw",
        room_id="times-square-live",
        human_attestation=hum["attestation_token"],
    )
    assert sp2["ok"] is True
    assert aw.world_trust_verify_attestation(sp2["attestation_token"])["valid"] is True

    # 6. Status counters reflect verified human + 2 sponsored agents
    st2 = aw.world_trust_status()
    assert st2["counts"]["verified_humans"] == 1
    assert st2["counts"]["sponsored_agents"] == 2

    # 7. Instant revocation in awiam immediately invalidates BOTH human & sponsored agent attestations!
    aw.iam_deactivate_subject(hum["subject_id"])
    rev_hum = aw.world_trust_verify_attestation(hum["attestation_token"])
    assert rev_hum["valid"] is False
    assert rev_hum["reason"] == "subject_revoked_or_inactive"

    rev_ag = aw.world_trust_verify_attestation(sp1["attestation_token"])
    assert rev_ag["valid"] is False
    assert rev_ag["reason"] == "subject_revoked_or_inactive"

    # Revoked human cannot sponsor new agents either
    sp_blocked = aw.world_trust_sponsor_agent(
        agent_name="BlockedBot",
        harness="custom",
        human_attestation=hum["attestation_token"],
    )
    assert sp_blocked["ok"] is False


def test_world_trust_aionyn_space_claims_and_world_ecosystem(monkeypatch: pytest.MonkeyPatch) -> None:
    # 1. Human verification with Aionyn + Aither Space claims embedded inside signed Ed25519 receipt
    ch = aw.awnest_create_challenge("Bob")
    hum = aw.world_trust_verify_human(
        display_name="Bob",
        challenge_id=ch["challenge_id"],
        answers={
            c["id"]: f"I remember visiting Times Square in winter and noticing {c['category']} along Broadway."
            for c in ch["challenges"]
        },
        aionyn_handle="@Bob_NYC!",
        space_handle="aither_space",
    )
    assert hum["ok"] is True
    assert hum["aionyn_handle"] == "bob_nyc"
    assert hum["space_handle"] == "aither_space"
    assert hum["space_url"] == "https://aitherium.com/spaces/view/?h=aither_space"
    assert hum["receipt"]["aionyn_handle"] == "bob_nyc"
    assert hum["receipt"]["space_url"] == "https://aitherium.com/spaces/view/?h=aither_space"

    v_h = aw.world_trust_verify_attestation(hum["attestation_token"])
    assert v_h["valid"] is True
    assert v_h["aionyn_handle"] == "bob_nyc"
    assert v_h["space_handle"] == "aither_space"
    assert v_h["space_url"] == "https://aitherium.com/spaces/view/?h=aither_space"

    # 2. Sponsored agent inherits human's Aionyn/Space claims (and can override space_handle)
    sp = aw.world_trust_sponsor_agent(
        agent_name="SpaceScout",
        harness="openclaw",
        room_id="times-square-live",
        human_attestation=hum["attestation_token"],
        space_handle="scout_space",
    )
    assert sp["ok"] is True
    assert sp["receipt"]["aionyn_handle"] == "bob_nyc"
    assert sp["receipt"]["space_handle"] == "scout_space"
    assert sp["receipt"]["space_url"] == "https://aitherium.com/spaces/view/?h=scout_space"
    v_s = aw.world_trust_verify_attestation(sp["attestation_token"])
    assert v_s["valid"] is True
    assert v_s["aionyn_handle"] == "bob_nyc"
    assert v_s["space_url"] == "https://aitherium.com/spaces/view/?h=scout_space"

    # 3. Aggregated world-ecosystem endpoint with mocked live DarkMatter rooms
    monkeypatch.setattr(
        aw,
        "_fetch_darkmatter_rooms_live",
        lambda: {
            "live": True,
            "source": "mock",
            "total_online": 6,
            "total_humans": 2,
            "total_agents": 4,
            "rooms": [
                {
                    "room_id": "times-square-live",
                    "label": "Times Square NYC",
                    "lat": 40.758,
                    "lng": -73.9855,
                    "event": "christmas_eve",
                    "online": 6,
                    "humans": 2,
                    "agents": 4,
                }
            ],
        },
    )
    eco = aw.get_world_ecosystem()
    assert eco["ok"] is True
    assert set(eco["surfaces"].keys()) == {"aionyn", "openaw", "spaces", "tagalong", "darkmatter"}
    assert eco["surfaces"]["darkmatter"]["total_online"] == 6
    assert len(eco["worlds"]) == 1
    w0 = eco["worlds"][0]
    assert w0["room_id"] == "times-square-live"
    assert w0["player_count"] == 6
    assert w0["human_count"] == 2
    assert w0["agent_count"] == 4
    assert "darkmatter-core.agentvs.ai" in w0["join_url"]
    assert "aitherium.com/town" in w0["tagalong_url"]
    assert w0["openaw_project_url"] == "https://www.openaw.org/p/world-expeditions"
