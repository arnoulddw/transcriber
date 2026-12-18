import logging

from mysql.connector import Error as MySQLError

from app.database import get_db, get_cursor

logger = logging.getLogger(__name__)


def init_db_command() -> None:
    cursor = get_cursor()
    conn = get_db()
    log_prefix = "[DB:Schema:MySQL]"
    logger.info(f"{log_prefix} Checking/Initializing 'users' table schema...")
    try:
        cursor.execute("SHOW TABLES LIKE 'roles'")
        if not cursor.fetchone():
            logger.error(f"{log_prefix} Cannot initialize 'users' table: 'roles' table does not exist yet.")
            raise RuntimeError("Roles table must exist before users table can be initialized.")
        cursor.fetchall()

        cursor.execute(
            '''
            CREATE TABLE IF NOT EXISTS users (
                id INT PRIMARY KEY AUTO_INCREMENT,
                username VARCHAR(80) UNIQUE NOT NULL,
                email VARCHAR(120) UNIQUE NOT NULL,
                password_hash VARCHAR(255),
                role_id INT,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                first_name VARCHAR(100),
                last_name VARCHAR(100),
                oauth_provider VARCHAR(50),
                oauth_provider_id VARCHAR(255),
                default_content_language VARCHAR(10),
                default_transcription_model VARCHAR(255),
                language VARCHAR(10) DEFAULT NULL,
                default_title_generation_model VARCHAR(100) DEFAULT NULL,
                default_workflow_model VARCHAR(100) DEFAULT NULL,
                default_live_transcription_model VARCHAR(255) DEFAULT NULL,
                enable_auto_title_generation BOOLEAN NOT NULL DEFAULT FALSE,
                plan_start_at TIMESTAMP NULL DEFAULT NULL,
                plan_end_at TIMESTAMP NULL DEFAULT NULL,
                FOREIGN KEY (role_id) REFERENCES roles (id) ON DELETE SET NULL,
                UNIQUE KEY uk_oauth (oauth_provider, oauth_provider_id),
                INDEX idx_username (username),
                INDEX idx_email (email),
                INDEX idx_oauth (oauth_provider, oauth_provider_id),
                INDEX idx_user_created_at (created_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            '''
        )
        logger.debug(f"{log_prefix} CREATE TABLE IF NOT EXISTS users executed.")

        get_db().commit()
        logger.info(f"{log_prefix} 'users' table schema verified/initialized successfully.")
    except MySQLError as err:
        logger.error(f"{log_prefix} MySQL error during 'users' table initialization: {err}", exc_info=True)
        get_db().rollback()
        raise
    except RuntimeError as e:
        logger.error(f"{log_prefix} Initialization dependency error: {e}")
        get_db().rollback()
        raise
    finally:
        pass
