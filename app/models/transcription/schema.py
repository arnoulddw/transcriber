from mysql.connector import Error as MySQLError

from app.database import get_cursor, get_db
from app.logging_config import get_logger


def init_db_command() -> None:
    """
    Initializes the 'transcriptions' table schema in the MySQL database.
    Called via the 'flask init-db' command or initialization sequence.
    Ensures the table and indices exist.
    Includes columns for user association, file metadata, status, and results.
    Uses transactions for atomicity.
    """
    cursor = get_cursor()
    logger = get_logger(__name__, component="DB:Schema:MySQL")
    logger.info("[DB:Schema:MySQL] Checking/Initializing 'transcriptions' table schema...")

    try:
        # --- Dependency Check: Ensure 'users' table exists first ---
        cursor.execute("SHOW TABLES LIKE 'users'")
        if not cursor.fetchone():
            logger.error("Cannot initialize 'transcriptions' table: 'users' table does not exist yet.")
            raise RuntimeError("User table must exist before transcriptions table can be initialized.")
        cursor.fetchall()  # Consume results if any

        create_table_sql = '''
            CREATE TABLE IF NOT EXISTS transcriptions (
                id VARCHAR(36) PRIMARY KEY,
                user_id INT NOT NULL,
                filename VARCHAR(255),
                generated_title VARCHAR(255) DEFAULT NULL,
                title_generation_status ENUM('pending', 'processing', 'success', 'failed', 'disabled') NOT NULL DEFAULT 'pending',
                file_size_mb DOUBLE,
                audio_length_minutes DOUBLE,
                detected_language VARCHAR(10),
                transcription_text MEDIUMTEXT,
                api_used VARCHAR(50),
                api_model VARCHAR(120) DEFAULT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP NULL DEFAULT NULL,
                status VARCHAR(20) DEFAULT 'pending',
                progress_log JSON,
                error_message TEXT,
                has_transcription_warning BOOLEAN NOT NULL DEFAULT FALSE,
                transcription_warning_detail JSON DEFAULT NULL,
                context_prompt_used BOOLEAN DEFAULT FALSE,
                downloaded BOOLEAN DEFAULT FALSE,
                is_hidden_from_user BOOLEAN NOT NULL DEFAULT FALSE,
                hidden_date TIMESTAMP NULL DEFAULT NULL,
                hidden_reason ENUM('USER_DELETED', 'RETENTION_POLICY') DEFAULT NULL,
                pending_workflow_prompt_text TEXT DEFAULT NULL,
                pending_workflow_prompt_title VARCHAR(100) DEFAULT NULL,
                pending_workflow_prompt_color VARCHAR(7) DEFAULT NULL,
                pending_workflow_origin_prompt_id INT DEFAULT NULL,
                public_api_invocation BOOLEAN NOT NULL DEFAULT FALSE,
                cost DECIMAL(10, 5) DEFAULT NULL,
                is_pinned BOOLEAN NOT NULL DEFAULT FALSE,

                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                INDEX idx_transcription_user (user_id),
                INDEX idx_transcription_status (status),
                INDEX idx_transcription_created_at (created_at),
                INDEX idx_transcription_api_used (api_used),
                INDEX idx_transcription_language (detected_language),
                INDEX idx_transcription_user_hidden_created (user_id, is_hidden_from_user, created_at),
                INDEX idx_transcription_hidden_date (is_hidden_from_user, hidden_date),
                INDEX idx_title_generation_status (title_generation_status),
                INDEX idx_transcription_user_pinned_created (user_id, is_pinned, created_at),
                FULLTEXT INDEX ftx_transcription_history (filename, generated_title, transcription_text)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        '''
        cursor.execute(create_table_sql)
        logger.debug("CREATE TABLE IF NOT EXISTS transcriptions executed.")

        get_db().commit()
        logger.info("[DB:Schema:MySQL] 'transcriptions' table schema verified/initialized.")

    except MySQLError as err:
        logger.error(f"MySQL error during 'transcriptions' table initialization: {err}", exc_info=True)
        get_db().rollback()
        raise
    except RuntimeError as e:  # Catch dependency errors
        logger.error(f"Initialization dependency error: {e}")
        get_db().rollback()
        raise
    finally:
        # The cursor is managed by the application context, so we don't close it here.
        pass
