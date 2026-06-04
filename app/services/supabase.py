from supabase import create_client, Client
from typing import Optional, Dict, Any, List
from datetime import datetime
from loguru import logger
from config import Config

class SupabaseServiceMeta(type):
    """Metaclass to make supabase accessible as a class property."""
    
    @property
    def supabase(cls) -> Client:
        """Access Supabase client as class property (no parentheses needed)."""
        return cls.get_client()

class SupabaseService(metaclass=SupabaseServiceMeta):
    """
    Supabase service for database operations.
    Handles all interactions with Supabase database.
    """
    
    _client: Optional[Client] = None
    
    @classmethod
    def get_client(cls) -> Client:
        """
        Get or create Supabase client instance (singleton pattern).
        """
        if cls._client is None:
            try:
                Config.validate()  # Ensure configuration is valid
                cls._client = create_client(
                    Config.SUPABASE_URL,
                    Config.SUPABASE_ANON_KEY
                )
                logger.info("Supabase client initialized successfully")
            except Exception as e:
                logger.error(f"Failed to initialize Supabase client: {str(e)}")
                raise
        
        return cls._client
    
    @classmethod
    def store_screening_session(
        cls,
        child_id: str,
        worker_id: str,
        age_months: int,
        speech_score: float,
        attention_score: float,
        hearing_score: float,
        expression_score: float,
        final_category: str,
        top_reasons: List[str],
        output_summary: str,
        recommendations_worker_te: str,
        recommendations_parent_te: str,
        recommendations_doctor_te: str,
        prediction_method: str,
        capture_lat: float,
        capture_lng: float,
        cues: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Store screening session results in Supabase.
        
        Args:
            child_id: Child's unique identifier
            worker_id: Worker's unique identifier
            age_months: Child's age in months
            speech_score: Speech language score (0-1)
            attention_score: Attention engagement score (0-1)
            hearing_score: Hearing response score (0-1)
            expression_score: Expression engagement score (0-1)
            final_category: Category (LOW_RISK, AT_RISK, HIGH_POTENTIAL)
            top_reasons: List of key indicators
            output_summary: Summary text
            recommendations_worker_te: Recommendations for worker in Telugu
            recommendations_parent_te: Recommendations for parent in Telugu
            recommendations_doctor_te: Recommendation note for doctor in Telugu
            prediction_method: Method used for categorization (ML_MODEL or RULE_BASED)
            capture_lat: GPS latitude
            capture_lng: GPS longitude
            cues: List of audio cue data
            
        Returns:
            Inserted record data
        """
        client = cls.get_client()
        
        session_data = {
            "child_id": child_id,
            "worker_id": worker_id,
            "age_months": age_months,
            "screened_at": datetime.utcnow().isoformat(),
            "speech_language_score": speech_score,
            "attention_engagement_score": attention_score,
            "hearing_response_score": hearing_score,
            "expression_engagement_score": expression_score,
            "final_category": final_category,
            "top_reasons": top_reasons,
            "output_summary": output_summary,
            "recommendations_worker_te": recommendations_worker_te,
            "recommendations_parent_te": recommendations_parent_te,
            "recommendations_doctor_te": recommendations_doctor_te,
            "prediction_method": prediction_method,
            "followup_required": final_category in ["MEDIUM_RISK", "HIGH_RISK"],
            "followup_completed": False,
            "capture_lat": capture_lat,
            "capture_lng": capture_lng,
            "cues": cues
        }
        
        # Backward-compatible insert for partially migrated schemas.
        removable_optional_fields = [
            "recommendations_doctor_te",
            "expression_engagement_score",
            "prediction_method",
        ]

        while True:
            try:
                response = client.table("screening_sessions").insert(session_data).execute()
                logger.info(f"Screening session stored for child_id: {child_id}")
                return response.data[0] if response.data else {}
            except Exception as e:
                error_text = str(e).lower()
                missing_field = next(
                    (field for field in removable_optional_fields if field in error_text and field in session_data),
                    None
                )
                if missing_field is not None:
                    logger.warning(
                        f"screening_sessions.{missing_field} missing in DB schema; retrying without this field"
                    )
                    session_data.pop(missing_field, None)
                    continue

                logger.error(f"Failed to store screening session: {str(e)}")
                raise
    
    @classmethod
    def create_child(
        cls,
        full_name: str,
        age_months: int,
        gender: str,
        parent_name: str,
        parent_phone: str,
        address: str,
        center_id: str,
    ) -> Dict[str, Any]:
        """
        Insert a new child into the children table.
        Maps frontend fields to the actual DB schema:
          full_name  → name
          age_months → age_months (column added via migration)
          address    → address    (column added via migration)
          center_id  → center_id  (column added via migration)
        Also auto-generates a human-readable student_id.
        """
        import uuid as _uuid
        from datetime import date, timedelta

        client = cls.get_client()

        # Generate student_id like CHILD_20250303_abc12
        short = str(_uuid.uuid4())[:5].upper()
        student_id = f"CHILD_{date.today().strftime('%Y%m%d')}_{short}"

        # Approximate date_of_birth from age_months
        dob = date.today() - timedelta(days=age_months * 30)

        row = {
            "id":           str(_uuid.uuid4()),
            "student_id":   student_id,
            "name":         full_name,
            "date_of_birth": dob.isoformat(),
            "gender":       gender,
            "parent_name":  parent_name,
            "parent_phone": parent_phone,
            "age_months":   age_months,
            "address":      address,
            "center_id":    center_id,
            "created_at":   datetime.utcnow().isoformat(),
        }

        try:
            response = client.table("children").insert(row).execute()
            logger.info(f"Child created: {student_id} ({full_name})")
            return response.data[0] if response.data else row
        except Exception as e:
            logger.error(f"Failed to create child: {str(e)}")
            raise

    @classmethod
    def get_children_by_center(cls, center_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all children for a specific center.
        
        Args:
            center_id: Center's unique identifier (UUID)
            
        Returns:
            List of children records
        """
        client = cls.get_client()
        
        try:
            # Query by center_id (which should be a UUID foreign key)
            response = client.table("children").select("*").eq("center_id", center_id).execute()
            logger.info(f"Fetched {len(response.data)} children for center: {center_id}")
            return response.data
        except Exception as e:
            logger.error(f"Failed to fetch children for center {center_id}: {str(e)}")
            raise

    @classmethod
    def get_children_by_center_with_last_screening(cls, center_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all children for a center and attach their latest screening info.
        Reduces N+1 calls from the frontend.
        """
        client = cls.get_client()

        try:
            children = client.table("children").select("*").eq("center_id", center_id).execute().data
            if not children:
                logger.info(f"No children found for center: {center_id}")
                return []

            child_ids = [c["id"] for c in children if c.get("id")]
            if not child_ids:
                return children

            all_sessions: List[Dict[str, Any]] = []

            # Fetch from hearing/speech screening_sessions (may not exist yet)
            try:
                hearing_sessions = (
                    client.table("screening_sessions")
                    .select(
                        "child_id, screened_at, final_category, "
                        "speech_language_score, attention_engagement_score, hearing_response_score, "
                        "expression_engagement_score"
                    )
                    .in_("child_id", child_ids)
                    .order("screened_at", desc=True)
                    .execute()
                ).data
                all_sessions.extend(hearing_sessions)
            except Exception:
                pass  # Table doesn't exist yet; skip silently

            # Fetch from autism screening sessions
            try:
                autism_sessions = (
                    client.table("autism_screening_sessions")
                    .select("child_id, created_at, overall_risk_level")
                    .in_("child_id", child_ids)
                    .order("created_at", desc=True)
                    .execute()
                ).data
                # Normalise autism fields to match hearing session shape
                for s in autism_sessions:
                    all_sessions.append({
                        "child_id": s.get("child_id"),
                        "screened_at": s.get("created_at"),
                        "final_category": s.get("overall_risk_level"),
                        "speech_language_score": None,
                        "attention_engagement_score": None,
                        "hearing_response_score": None,
                        "expression_engagement_score": None,
                    })
            except Exception:
                pass  # Table doesn't exist yet; skip silently

            # Sort all sessions newest-first and pick latest per child
            all_sessions.sort(key=lambda s: s.get("screened_at") or "", reverse=True)

            latest_by_child: Dict[str, Dict[str, Any]] = {}
            for s in all_sessions:
                cid = s.get("child_id")
                if cid and cid not in latest_by_child:
                    latest_by_child[cid] = s

            for child in children:
                latest = latest_by_child.get(child.get("id"))
                if not latest:
                    continue

                speech = float(latest.get("speech_language_score") or 0.0)
                attention = float(latest.get("attention_engagement_score") or 0.0)
                hearing = float(latest.get("hearing_response_score") or 0.0)
                expression_raw = latest.get("expression_engagement_score")
                if expression_raw is None:
                    overall = round((speech * 0.4 + attention * 0.4 + hearing * 0.2) * 100)
                else:
                    expression = float(expression_raw or 0.0)
                    overall = round(
                        (speech * 0.35 + attention * 0.30 + hearing * 0.20 + expression * 0.15) * 100
                    )

                child["last_screening_date"] = latest.get("screened_at")
                child["last_risk_level"] = latest.get("final_category")
                child["last_score"] = overall

            logger.info(f"Fetched {len(children)} children with last screening for center: {center_id}")
            return children
        except Exception as e:
            logger.error(f"Failed to fetch children with last screening for center {center_id}: {str(e)}")
            raise
    
    @classmethod
    def get_child_by_id(cls, child_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch a specific child by their UUID ID.
        
        Args:
            child_id: Child's unique identifier (UUID from 'id' column)
            
        Returns:
            Child record or None
        """
        client = cls.get_client()
        
        try:
            # FIXED: Use 'id' column (UUID primary key) instead of 'student_id'
            response = client.table("children").select("*").eq("id", child_id).execute()
            if response.data:
                logger.info(f"Found child with id: {child_id}")
                return response.data[0]
            logger.warning(f"No child found with id: {child_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to fetch child {child_id}: {str(e)}")
            raise
    
    @classmethod
    def get_child_by_student_id(cls, student_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch a specific child by their student ID.
        
        Args:
            student_id: Child's student identifier (e.g., 'CHILD_001')
            
        Returns:
            Child record or None
        """
        client = cls.get_client()
        
        try:
            response = client.table("children").select("*").eq("student_id", student_id).execute()
            if response.data:
                logger.info(f"Found child with student_id: {student_id}")
                return response.data[0]
            logger.warning(f"No child found with student_id: {student_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to fetch child by student_id {student_id}: {str(e)}")
            raise
    
    @classmethod
    def get_followups_by_center(cls, center_id: str) -> List[Dict[str, Any]]:
        """
        Fetch all follow-ups for a specific center.
        
        Args:
            center_id: Center's unique identifier (UUID)
            
        Returns:
            List of follow-up records with joined children data
        """
        client = cls.get_client()
        
        all_followups: List[Dict[str, Any]] = []

        # Hearing/speech follow-ups (table may not exist yet)
        try:
            response = (
                client.table("screening_sessions")
                .select("*, children!inner(*)")
                .eq("followup_required", True)
                .eq("children.center_id", center_id)
                .order("screened_at", desc=True)
                .execute()
            )
            all_followups.extend(response.data)
        except Exception:
            pass  # Table doesn't exist yet; skip silently

        # Autism follow-ups
        try:
            response = (
                client.table("autism_screening_sessions")
                .select("*, children!inner(*)")
                .eq("followup_required", True)
                .eq("children.center_id", center_id)
                .order("created_at", desc=True)
                .execute()
            )
            for row in response.data:
                row.setdefault("screened_at", row.get("created_at"))
                row.setdefault("final_category", row.get("overall_risk_level"))
                row["screening_type"] = "autism"
            all_followups.extend(response.data)
        except Exception:
            pass  # Table doesn't exist yet; skip silently

        all_followups.sort(key=lambda r: r.get("screened_at") or "", reverse=True)
        logger.info(f"Fetched {len(all_followups)} follow-ups for center: {center_id}")
        return all_followups
    
    @classmethod
    def get_screening_results(cls, child_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """
        Fetch screening results for a specific child from both hearing and autism tables.

        Args:
            child_id: Child's unique identifier (UUID)
            limit: Maximum number of results to return

        Returns:
            List of screening session records, newest first
        """
        client = cls.get_client()
        all_results: List[Dict[str, Any]] = []

        # Hearing/speech screenings (table may not exist yet)
        try:
            response = (
                client.table("screening_sessions")
                .select("*")
                .eq("child_id", child_id)
                .order("screened_at", desc=True)
                .limit(limit)
                .execute()
            )
            all_results.extend(response.data)
        except Exception:
            pass  # Table doesn't exist yet; skip silently

        # Autism screenings
        try:
            response = (
                client.table("autism_screening_sessions")
                .select("*")
                .eq("child_id", child_id)
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            for row in response.data:
                # Normalise to a consistent shape
                row.setdefault("screened_at", row.get("created_at"))
                row.setdefault("final_category", row.get("overall_risk_level"))
                row["screening_type"] = "autism"
            all_results.extend(response.data)
        except Exception:
            pass  # Table doesn't exist yet; skip silently

        # Sort combined results newest-first and apply limit
        all_results.sort(key=lambda r: r.get("screened_at") or "", reverse=True)
        all_results = all_results[:limit]

        logger.info(f"Fetched {len(all_results)} screening results for child: {child_id}")
        return all_results
    
    @classmethod
    def update_followup_status(
        cls,
        session_id: str,
        followup_notes: str,
        followup_completed: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Update follow-up status for a screening session.
        
        Args:
            session_id: Screening session ID (UUID)
            followup_notes: Notes from the follow-up
            followup_completed: Whether follow-up is completed
            
        Returns:
            Updated record or None if not found
        """
        client = cls.get_client()
        
        update_data = {
            "followup_notes": followup_notes,
            "followup_completed": followup_completed,
            "followup_completed_at": datetime.utcnow().isoformat() if followup_completed else None
        }
        
        try:
            response = (
                client.table("screening_sessions")
                .update(update_data)
                .eq("id", session_id)
                .execute()
            )
            if response.data:
                logger.info(f"Follow-up status updated for session: {session_id}")
                return response.data[0]
            logger.warning(f"No session found with id: {session_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to update follow-up status: {str(e)}")
            raise
    
    @classmethod
    def get_user_by_phone(cls, phone: str) -> Optional[Dict[str, Any]]:
        """
        Fetch user by phone number from the users table.
        Schema: id (uuid), email, role, name, phone, created_at

        Args:
            phone: 10-digit phone number string

        Returns:
            User record or None if not found
        """
        client = cls.get_client()

        try:
            response = (
                client.table("users")
                .select("id, name, phone, role, email, center_id")
                .eq("phone", phone)
                .limit(1)
                .execute()
            )
            if not response.data:
                logger.warning(f"No user found with phone: {phone}")
                return None

            user = response.data[0]
            # center_id is UUID; return empty string for center_name (no centers table)
            user["center_name"] = ""
            logger.info(f"Found user with phone: {phone}")
            return user
        except Exception as e:
            logger.error(f"Failed to fetch user by phone {phone}: {str(e)}")
            raise

    @classmethod
    def get_user_by_id(cls, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch user by their UUID primary key.
        Schema: id (uuid), email, role, name, phone, created_at

        Args:
            user_id: UUID string (the 'id' column)

        Returns:
            User record or None
        """
        client = cls.get_client()

        try:
            response = (
                client.table("users")
                .select("id, name, phone, role, email, center_id")
                .eq("id", user_id)
                .limit(1)
                .execute()
            )
            if response.data:
                user = response.data[0]
                user["center_name"] = ""
                logger.info(f"Found user with id: {user_id}")
                return user
            logger.warning(f"No user found with id: {user_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to fetch user by id {user_id}: {str(e)}")
            raise

    @classmethod
    def get_worker_by_worker_id(cls, worker_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch user by their UUID id.
        Kept for backward compatibility with screening routes.
        Schema: id (uuid), email, role, name, phone, created_at

        Args:
            worker_id: UUID (the 'id' column in users table)

        Returns:
            User record or None
        """
        client = cls.get_client()

        try:
            response = (
                client.table("users")
                .select("id, name, phone, role, email, center_id")
                .eq("id", worker_id)
                .limit(1)
                .execute()
            )
            if response.data:
                user = response.data[0]
                user["center_name"] = ""
                logger.info(f"Found user with id: {worker_id}")
                return user
            logger.warning(f"No user found with id: {worker_id}")
            return None
        except Exception as e:
            logger.error(f"Failed to fetch user by id {worker_id}: {str(e)}")
            raise