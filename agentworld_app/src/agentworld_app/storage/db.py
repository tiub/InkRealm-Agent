from __future__ import annotations

import sqlite3
import threading
from pathlib import Path


class AgentWorldDatabase:
    SCHEMA_VERSION = 7

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30.0)
        self.connection.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self._configure_connection()
        self.initialize_schema()

    def _configure_connection(self) -> None:
        with self.lock:
            self.connection.execute("PRAGMA busy_timeout=30000;")
            self.connection.execute("PRAGMA foreign_keys=ON;")
            try:
                self.connection.execute("PRAGMA journal_mode=WAL;")
                self.connection.execute("PRAGMA synchronous=NORMAL;")
            except sqlite3.OperationalError:
                pass
            self.connection.commit()

    def initialize_schema(self) -> None:
        with self.lock:
            self._create_base_schema()
            self._apply_migrations()
            self._create_artifact_indexes()
            self.connection.execute(f"PRAGMA user_version={self.SCHEMA_VERSION}")
            self.connection.commit()

    def _create_base_schema(self) -> None:
        cursor = self.connection.cursor()
        cursor.executescript(
            """
            CREATE TABLE IF NOT EXISTS novel_projects (
                project_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                genre TEXT NOT NULL,
                premise TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS canon_entries (
                canon_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                status TEXT NOT NULL,
                source_chain_id TEXT,
                source_packet_id TEXT,
                version INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_canon_project_status
            ON canon_entries(project_id, status);

            CREATE INDEX IF NOT EXISTS idx_canon_project_category
            ON canon_entries(project_id, category);

            CREATE TABLE IF NOT EXISTS artifacts (
                artifact_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                version INTEGER NOT NULL,
                source_chain_id TEXT,
                created_by TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                source_packet_id TEXT,
                chapter_number INTEGER,
                volume_number INTEGER,
                room_stage TEXT,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_artifacts_project_kind
            ON artifacts(project_id, kind);

            CREATE TABLE IF NOT EXISTS chapter_records (
                chapter_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                volume_number INTEGER NOT NULL,
                chapter_number INTEGER NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                brief_artifact_id TEXT,
                draft_artifact_id TEXT,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_chapter_records_position
            ON chapter_records(project_id, volume_number, chapter_number);

            CREATE TABLE IF NOT EXISTS character_profiles (
                character_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                role TEXT NOT NULL,
                summary TEXT NOT NULL,
                status TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_character_profiles_name
            ON character_profiles(project_id, name);

            CREATE TABLE IF NOT EXISTS foreshadow_entries (
                foreshadow_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                title TEXT NOT NULL,
                setup TEXT NOT NULL,
                payoff_target TEXT NOT NULL,
                status TEXT NOT NULL,
                source_chapter_id TEXT,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_foreshadow_entries_status
            ON foreshadow_entries(project_id, status);

            CREATE TABLE IF NOT EXISTS agent_profiles (
                agent_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                label TEXT NOT NULL,
                description TEXT NOT NULL,
                kind TEXT NOT NULL,
                source TEXT NOT NULL,
                status TEXT NOT NULL,
                system_prompt TEXT,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_agent_profiles_project
            ON agent_profiles(project_id);

            CREATE TABLE IF NOT EXISTS agent_evaluations (
                evaluation_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                evaluator_agent_id TEXT,
                score INTEGER NOT NULL,
                strengths TEXT NOT NULL,
                weaknesses TEXT NOT NULL,
                recommendations TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(agent_id) REFERENCES agent_profiles(agent_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_agent_evaluations_agent
            ON agent_evaluations(project_id, agent_id, created_at);

            CREATE TABLE IF NOT EXISTS rooms (
                room_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                stage TEXT NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                owner_agent_id TEXT NOT NULL,
                status TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(owner_agent_id) REFERENCES agent_profiles(agent_id)
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_rooms_project_stage
            ON rooms(project_id, stage);

            CREATE TABLE IF NOT EXISTS room_members (
                room_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                role TEXT NOT NULL,
                joined_at TEXT NOT NULL,
                PRIMARY KEY(room_id, agent_id),
                FOREIGN KEY(room_id) REFERENCES rooms(room_id) ON DELETE CASCADE,
                FOREIGN KEY(agent_id) REFERENCES agent_profiles(agent_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_room_members_room
            ON room_members(room_id);

            CREATE TABLE IF NOT EXISTS workflow_states (
                project_id TEXT PRIMARY KEY,
                current_stage TEXT NOT NULL,
                active_room_stage TEXT NOT NULL,
                status TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS room_threads (
                room_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                stage TEXT NOT NULL,
                current_chain_id TEXT NOT NULL,
                previous_chain_id TEXT,
                metadata_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(room_id) REFERENCES rooms(room_id) ON DELETE CASCADE,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_room_threads_project_stage
            ON room_threads(project_id, stage);

            CREATE TABLE IF NOT EXISTS channel_posts (
                post_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                room_id TEXT NOT NULL,
                room_stage TEXT NOT NULL,
                domain TEXT NOT NULL,
                title TEXT NOT NULL,
                proposer_name TEXT NOT NULL,
                motivation TEXT NOT NULL DEFAULT '',
                impact_scope TEXT NOT NULL DEFAULT '',
                alternatives TEXT NOT NULL DEFAULT '',
                risks TEXT NOT NULL DEFAULT '',
                existing_coverage TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                acceptance_item_id TEXT,
                published_material_id TEXT,
                parent_post_id TEXT,
                relation_type TEXT NOT NULL DEFAULT 'post',
                source_material_id TEXT,
                current_chain_id TEXT NOT NULL,
                previous_chain_id TEXT,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(room_id) REFERENCES rooms(room_id) ON DELETE CASCADE,
                FOREIGN KEY(acceptance_item_id) REFERENCES acceptance_items(item_id),
                FOREIGN KEY(parent_post_id) REFERENCES channel_posts(post_id),
                FOREIGN KEY(source_material_id) REFERENCES public_materials(material_id)
            );

            CREATE INDEX IF NOT EXISTS idx_channel_posts_room
            ON channel_posts(project_id, room_stage, status, updated_at DESC);

            CREATE INDEX IF NOT EXISTS idx_channel_posts_parent
            ON channel_posts(project_id, parent_post_id, updated_at DESC);

            CREATE TABLE IF NOT EXISTS public_materials (
                material_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                source_post_id TEXT NOT NULL,
                room_stage TEXT NOT NULL,
                domain TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                active_revision_id TEXT,
                current_version INTEGER NOT NULL DEFAULT 0,
                review_acceptance_item_id TEXT,
                review_result_id TEXT,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(source_post_id) REFERENCES channel_posts(post_id) ON DELETE CASCADE,
                FOREIGN KEY(review_acceptance_item_id) REFERENCES acceptance_items(item_id)
            );

            CREATE INDEX IF NOT EXISTS idx_public_materials_project_status
            ON public_materials(project_id, status, updated_at DESC);

            CREATE TABLE IF NOT EXISTS public_material_revisions (
                revision_id TEXT PRIMARY KEY,
                material_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                source_post_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                status TEXT NOT NULL,
                review_acceptance_item_id TEXT,
                review_result_id TEXT,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(material_id) REFERENCES public_materials(material_id) ON DELETE CASCADE,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(source_post_id) REFERENCES channel_posts(post_id) ON DELETE CASCADE,
                FOREIGN KEY(review_acceptance_item_id) REFERENCES acceptance_items(item_id)
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_public_material_revisions_material_version
            ON public_material_revisions(material_id, version);

            CREATE INDEX IF NOT EXISTS idx_public_material_revisions_material_status
            ON public_material_revisions(material_id, status, updated_at DESC);

            CREATE TABLE IF NOT EXISTS material_impact_links (
                impact_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                material_id TEXT NOT NULL,
                revision_id TEXT,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                impact_action TEXT NOT NULL,
                status TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                resolved_at TEXT,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(material_id) REFERENCES public_materials(material_id) ON DELETE CASCADE,
                FOREIGN KEY(revision_id) REFERENCES public_material_revisions(revision_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_material_impact_links_material_status
            ON material_impact_links(material_id, status, updated_at DESC);

            CREATE INDEX IF NOT EXISTS idx_material_impact_links_target
            ON material_impact_links(project_id, target_type, target_id, status, updated_at DESC);

            CREATE TABLE IF NOT EXISTS acceptance_items (
                item_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                room_stage TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_key TEXT NOT NULL,
                title TEXT NOT NULL,
                supplemental_content TEXT NOT NULL DEFAULT '',
                expected_result TEXT NOT NULL DEFAULT '',
                discussion_direction TEXT NOT NULL DEFAULT '',
                acceptance_criteria_json TEXT NOT NULL,
                status TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                has_history INTEGER NOT NULL DEFAULT 0,
                latest_result_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_acceptance_items_unique_source
            ON acceptance_items(project_id, room_stage, source_type, source_key);

            CREATE INDEX IF NOT EXISTS idx_acceptance_items_room_status
            ON acceptance_items(project_id, room_stage, status, sort_order, created_at);

            CREATE TABLE IF NOT EXISTS acceptance_item_results (
                result_id TEXT PRIMARY KEY,
                item_id TEXT NOT NULL,
                result_type TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                content TEXT NOT NULL,
                linked_canon_id TEXT,
                linked_artifact_id TEXT,
                linked_chapter_id TEXT,
                source_chain_id TEXT,
                source_packet_id TEXT,
                review_score INTEGER,
                review_passed INTEGER,
                review_reason TEXT,
                review_gaps_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(item_id) REFERENCES acceptance_items(item_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_acceptance_item_results_item
            ON acceptance_item_results(item_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS background_jobs (
                job_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                chain_id TEXT NOT NULL,
                status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                result_json TEXT,
                steps_json TEXT NOT NULL,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_background_jobs_project_kind
            ON background_jobs(project_id, kind, updated_at DESC);

            CREATE TABLE IF NOT EXISTS rollback_requests (
                rollback_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                source_room_stage TEXT NOT NULL,
                target_room_stage TEXT NOT NULL,
                severity TEXT NOT NULL,
                reason TEXT NOT NULL,
                expected_fix TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                source_acceptance_item_id TEXT,
                target_acceptance_item_id TEXT,
                source_chain_id TEXT,
                source_packet_id TEXT,
                resolution_note TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                resolved_at TEXT,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_rollback_requests_project_status
            ON rollback_requests(project_id, status, severity, updated_at DESC);

            CREATE INDEX IF NOT EXISTS idx_rollback_requests_target_stage
            ON rollback_requests(project_id, target_room_stage, status, updated_at DESC);

            CREATE TABLE IF NOT EXISTS content_documents (
                document_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                family TEXT NOT NULL,
                doc_type TEXT NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL,
                current_revision_id TEXT,
                source_mode TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_content_documents_project_family
            ON content_documents(project_id, family, doc_type, status, updated_at DESC);

            CREATE TABLE IF NOT EXISTS content_revisions (
                revision_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                raw_content TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(document_id) REFERENCES content_documents(document_id) ON DELETE CASCADE
            );

            CREATE UNIQUE INDEX IF NOT EXISTS idx_content_revisions_document_version
            ON content_revisions(document_id, version);

            CREATE TABLE IF NOT EXISTS content_blocks (
                block_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                revision_id TEXT NOT NULL,
                block_type TEXT NOT NULL,
                block_subtype TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                order_index INTEGER NOT NULL DEFAULT 0,
                raw_content TEXT NOT NULL DEFAULT '',
                structured_payload_json TEXT NOT NULL,
                parent_block_id TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(document_id) REFERENCES content_documents(document_id) ON DELETE CASCADE,
                FOREIGN KEY(revision_id) REFERENCES content_revisions(revision_id) ON DELETE CASCADE,
                FOREIGN KEY(parent_block_id) REFERENCES content_blocks(block_id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_content_blocks_revision
            ON content_blocks(revision_id, order_index, created_at);

            CREATE TABLE IF NOT EXISTS content_relations (
                relation_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                source_target_type TEXT NOT NULL,
                source_id TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                target_target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_content_relations_source
            ON content_relations(project_id, source_target_type, source_id, relation_type, created_at DESC);

            CREATE INDEX IF NOT EXISTS idx_content_relations_target
            ON content_relations(project_id, target_target_type, target_id, relation_type, created_at DESC);

            CREATE TABLE IF NOT EXISTS content_scopes (
                scope_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                target_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                dimension TEXT NOT NULL,
                scope_key TEXT NOT NULL DEFAULT '',
                scope_value TEXT NOT NULL,
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_content_scopes_dimension
            ON content_scopes(project_id, dimension, scope_value, sort_order, created_at);

            CREATE INDEX IF NOT EXISTS idx_content_scopes_target
            ON content_scopes(project_id, target_type, target_id, dimension, sort_order);

            CREATE TABLE IF NOT EXISTS discussion_sessions (
                session_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                room_stage TEXT NOT NULL,
                acceptance_item_id TEXT NOT NULL,
                host_agent TEXT NOT NULL,
                participants_json TEXT NOT NULL,
                status TEXT NOT NULL,
                topic TEXT NOT NULL DEFAULT '',
                conclusion_summary TEXT,
                round_count INTEGER NOT NULL DEFAULT 0,
                revision_of TEXT,
                created_at TEXT NOT NULL,
                concluded_at TEXT,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(acceptance_item_id) REFERENCES acceptance_items(item_id)
            );

            CREATE INDEX IF NOT EXISTS idx_discussion_sessions_project_stage
            ON discussion_sessions(project_id, room_stage, status, created_at DESC);

            CREATE INDEX IF NOT EXISTS idx_discussion_sessions_acceptance_item
            ON discussion_sessions(acceptance_item_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS discussion_messages (
                message_id TEXT PRIMARY KEY,
                discussion_session_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                content TEXT NOT NULL,
                message_type TEXT NOT NULL,
                packet_id TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(discussion_session_id) REFERENCES discussion_sessions(session_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_discussion_messages_session
            ON discussion_messages(discussion_session_id, created_at ASC);

            CREATE TABLE IF NOT EXISTS source_provenance (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                artifact_id TEXT NOT NULL,
                section_path TEXT NOT NULL DEFAULT '',
                discussion_session_id TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                message_snippet TEXT NOT NULL DEFAULT '',
                contribution_type TEXT NOT NULL,
                confidence REAL NOT NULL DEFAULT 0.5,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES novel_projects(project_id) ON DELETE CASCADE,
                FOREIGN KEY(artifact_id) REFERENCES artifacts(artifact_id) ON DELETE CASCADE,
                FOREIGN KEY(discussion_session_id) REFERENCES discussion_sessions(session_id)
            );

            CREATE INDEX IF NOT EXISTS idx_source_provenance_artifact
            ON source_provenance(artifact_id, created_at DESC);

            CREATE INDEX IF NOT EXISTS idx_source_provenance_discussion
            ON source_provenance(discussion_session_id, created_at DESC);
            """
        )

    def _apply_migrations(self) -> None:
        version = int(self.connection.execute("PRAGMA user_version").fetchone()[0])
        if version < 1:
            version = 1
        if version < 2:
            self._migrate_to_v2()
            version = 2
        if version < 3:
            self._migrate_to_v3()
            version = 3
        if version < 4:
            self._migrate_to_v4()
            version = 4
        if version < 5:
            self._migrate_to_v5()
            version = 5
        if version < 6:
            self._migrate_to_v6()
        if version < 7:
            self._migrate_to_v7()

    def _migrate_to_v2(self) -> None:
        self._ensure_column("rooms", "description", "TEXT NOT NULL DEFAULT ''")
        self._ensure_column("artifacts", "source_packet_id", "TEXT")
        self._ensure_column("artifacts", "chapter_number", "INTEGER")
        self._ensure_column("artifacts", "volume_number", "INTEGER")
        self._ensure_column("artifacts", "room_stage", "TEXT")
        self._create_base_schema()

    def _migrate_to_v3(self) -> None:
        self._ensure_column("rooms", "sort_order", "INTEGER NOT NULL DEFAULT 0")
        self._backfill_room_sort_order()
        self._create_base_schema()

    def _migrate_to_v4(self) -> None:
        self._create_base_schema()

    def _migrate_to_v5(self) -> None:
        self._create_base_schema()

    def _migrate_to_v6(self) -> None:
        self._create_base_schema()

    def _migrate_to_v7(self) -> None:
        self._ensure_column("acceptance_items", "evaluation_result_json", "TEXT")
        self._ensure_column("acceptance_items", "last_revision_reason", "TEXT")
        self._ensure_column("acceptance_items", "revision_history_json", "TEXT")
        self._create_base_schema()

    def _backfill_room_sort_order(self) -> None:
        rows = self.connection.execute(
            """
            SELECT room_id, project_id, stage, created_at
            FROM rooms
            ORDER BY project_id ASC, created_at ASC
            """
        ).fetchall()
        if not rows:
            return

        default_orders = {
            "stage1_world": 100,
            "stage2_outline": 200,
            "stage3_director": 300,
        }
        custom_order_by_project: dict[str, int] = {}

        for row in rows:
            project_id = row["project_id"]
            stage = row["stage"]
            if stage in default_orders:
                sort_order = default_orders[stage]
            else:
                next_order = custom_order_by_project.get(project_id, 400)
                sort_order = next_order
                custom_order_by_project[project_id] = next_order + 10
            self.connection.execute(
                "UPDATE rooms SET sort_order = ? WHERE room_id = ?",
                (sort_order, row["room_id"]),
            )

    def _create_artifact_indexes(self) -> None:
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_artifacts_project_kind_chapter
            ON artifacts(project_id, kind, chapter_number, volume_number, version DESC)
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_artifacts_room_stage
            ON artifacts(project_id, room_stage, created_at)
            """
        )

    def _ensure_column(self, table: str, column: str, ddl: str) -> None:
        columns = {row["name"] for row in self.connection.execute(f"PRAGMA table_info({table})").fetchall()}
        if column in columns:
            return
        self.connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")

    def close(self) -> None:
        with self.lock:
            self.connection.close()
