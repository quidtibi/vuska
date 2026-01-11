"""
ModelView custom per SQLAdmin.
"""
from sqladmin import ModelView
from starlette.requests import Request
from sqlalchemy import select
from wtforms import TextAreaField, ValidationError
import json
from ..models import User, Station, MeasureType, AutoFetchConfig, ChangeLog
from ..models.user import UserRole


class JSONField(TextAreaField):
    """
    Custom WTForms field per gestire campi JSON.

    Serializza dict Python -> JSON string (per il form)
    Deserializza JSON string -> dict Python (per il database)
    """

    def _value(self):
        """Converte il valore Python in stringa JSON per il form"""
        if self.data is None:
            return ""
        if isinstance(self.data, str):
            return self.data
        # Pretty print JSON per migliore leggibilità
        return json.dumps(self.data, indent=2, ensure_ascii=False)

    def process_formdata(self, valuelist):
        """Converte la stringa JSON dal form in dict Python"""
        if not valuelist or not valuelist[0]:
            self.data = {}
            return

        try:
            # Parse JSON string -> Python dict
            self.data = json.loads(valuelist[0])
        except json.JSONDecodeError as e:
            raise ValidationError(f"JSON non valido: {str(e)}")

    def pre_validate(self, form):
        """Validazione extra: assicura che sia un dict"""
        if self.data is not None and not isinstance(self.data, dict):
            raise ValidationError("Il valore deve essere un oggetto JSON valido")


class UserAdmin(ModelView, model=User):
    """Admin view per User - solo ROOT può accedere"""

    name = "Utente"
    name_plural = "Utenti"
    icon = "fa-solid fa-user"

    # Colonne da mostrare
    column_list = [
        User.id,
        User.username,
        User.role,
        User.is_active,
        User.created_at,
        User.updated_at
    ]

    column_searchable_list = [User.username]
    column_sortable_list = [User.id, User.username, User.role, User.created_at]
    column_default_sort = [(User.created_at, True)]

    # Dettagli
    column_details_list = [
        User.id,
        User.username,
        User.role,
        User.is_active,
        User.stations,
        User.created_at,
        User.updated_at
    ]

    # Form (password_hash escluso - usare API POST /auth/change-password)
    form_columns = [
        User.username,
        User.role,
        User.is_active,
        User.stations
    ]

    # Labels italiani
    column_labels = {
        User.username: "Username",
        User.role: "Ruolo",
        User.is_active: "Attivo",
        User.stations: "Stazioni Assegnate",
        User.created_at: "Creato il",
        User.updated_at: "Aggiornato il"
    }

    # Messaggio helper per cambio password
    form_widget_args = {
        "username": {
            "placeholder": "Per cambiare la password, usare l'endpoint API POST /apiV1/auth/change-password"
        }
    }

    def is_accessible(self, request: Request) -> bool:
        """Solo ROOT può gestire utenti"""
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user
        return user.role == UserRole.ROOT.value

    def is_visible(self, request: Request) -> bool:
        """Visibile solo a ROOT"""
        return self.is_accessible(request)


class StationAdmin(ModelView, model=Station):
    """Admin view per Station - ROOT vede tutto, EDITOR solo le sue"""

    name = "Stazione"
    name_plural = "Stazioni"
    icon = "fa-solid fa-tower-broadcast"

    # Colonne da mostrare
    column_list = [
        Station.id,
        Station.name,
        Station.enabled,
        Station.latitude,
        Station.longitude,
        Station.altitude,
        Station.created_at
    ]

    column_searchable_list = [Station.name, Station.description]
    column_sortable_list = [Station.id, Station.name, Station.created_at]
    column_default_sort = [(Station.name, False)]

    # Dettagli
    column_details_list = [
        Station.id,
        Station.name,
        Station.enabled,
        Station.latitude,
        Station.longitude,
        Station.altitude,
        Station.description,
        Station.change_log_records,
        Station.auto_fetch_config_rel,
        Station.api_key,
        Station.measure_types,
        Station.broken_measure_types,
        Station.users,
        Station.created_at,
        Station.updated_at
    ]

    # Form
    form_columns = [
        Station.name,
        Station.enabled,
        Station.latitude,
        Station.longitude,
        Station.altitude,
        Station.description,
        Station.measure_types,
        Station.broken_measure_types,
    ]

    # Labels italiani
    column_labels = {
        Station.name: "Nome",
        Station.enabled: "Abilitata",
        Station.latitude: "Latitudine",
        Station.longitude: "Longitudine",
        Station.altitude: "Altitudine (m)",
        Station.description: "Descrizione",
        Station.change_log_records: "Registro Modifiche",
        Station.auto_fetch_config_rel: "Configurazione Auto-Fetch",
        Station.api_key: "API Key",
        Station.measure_types: "Tipi di Misura",
        Station.broken_measure_types: "Sensori Rotti",
        Station.users: "Utenti Assegnati",
        Station.created_at: "Creata il",
        Station.updated_at: "Aggiornata il"
    }

    # Widget custom per textarea
    form_overrides = {
        "descrizione": TextAreaField,
    }

    form_args = {
        "descrizione": {
            "render_kw": {"rows": 4}
        }
    }

    def is_accessible(self, request: Request) -> bool:
        """ROOT e EDITOR possono accedere"""
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user
        return user.role in [UserRole.ROOT.value, UserRole.EDITOR.value]

    async def get_list_query(self, request: Request):
        """
        Filtra le stazioni in base al ruolo:
        - ROOT: vede tutte le stazioni
        - EDITOR: vede solo le sue stazioni assegnate
        """
        query = select(Station)

        if hasattr(request.state, "user"):
            user = request.state.user

            # EDITOR vede solo le sue stazioni
            if user.role == UserRole.EDITOR.value:
                station_ids = [s.id for s in user.stations]
                query = query.where(Station.id.in_(station_ids))

        return query

    def is_action_allowed(self, request: Request, name: str) -> bool:
        """
        Permessi per azioni:
        - ROOT: può fare tutto
        - EDITOR: può modificare solo le sue stazioni
        """
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user

        # ROOT può fare tutto
        if user.role == UserRole.ROOT.value:
            return True

        # EDITOR può solo modificare (no create/delete)
        if user.role == UserRole.EDITOR.value:
            return name in ["edit", "detail"]

        return False


class MeasureTypeAdmin(ModelView, model=MeasureType):
    """Admin view per MeasureType - solo ROOT può modificare"""

    name = "Tipo Campione"
    name_plural = "Tipi Campione"
    icon = "fa-solid fa-vial"

    # Colonne da mostrare
    column_list = [
        MeasureType.id,
        MeasureType.name,
        MeasureType.description,
        MeasureType.minimum,
        MeasureType.maximum,
        MeasureType.created_at
    ]

    column_searchable_list = [MeasureType.name, MeasureType.description]
    column_sortable_list = [MeasureType.id, MeasureType.name, MeasureType.created_at]
    column_default_sort = [(MeasureType.name, False)]

    # Dettagli
    column_details_list = [
        MeasureType.id,
        MeasureType.name,
        MeasureType.description,
        MeasureType.minimum,
        MeasureType.maximum,
        MeasureType.stations,
        MeasureType.created_at,
        MeasureType.updated_at
    ]

    # Form
    form_columns = [
        MeasureType.name,
        MeasureType.description,
        MeasureType.minimum,
        MeasureType.maximum,
    ]

    # Labels italiani
    column_labels = {
        MeasureType.name: "Tipo",
        MeasureType.description: "Descrizione",
        MeasureType.minimum: "Valore Minimo",
        MeasureType.maximum: "Valore Massimo",
        MeasureType.stations: "Stazioni",
        MeasureType.created_at: "Creato il",
        MeasureType.updated_at: "Aggiornato il"
    }

    def is_accessible(self, request: Request) -> bool:
        """ROOT e EDITOR possono vedere"""
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user
        return user.role in [UserRole.ROOT.value, UserRole.EDITOR.value]

    def is_action_allowed(self, request: Request, name: str) -> bool:
        """Solo ROOT può modificare"""
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user

        # ROOT può fare tutto
        if user.role == UserRole.ROOT.value:
            return True

        # EDITOR può solo vedere (detail)
        if user.role == UserRole.EDITOR.value:
            return name == "detail"

        return False


class AutoFetchConfigAdmin(ModelView, model=AutoFetchConfig):
    """Admin view per AutoFetchConfig - ROOT e EDITOR possono modificare"""

    name = "Configurazione Auto-Fetch"
    name_plural = "Configurazioni Auto-Fetch"
    icon = "fa-solid fa-download"

    # Colonne da mostrare
    column_list = [
        AutoFetchConfig.id,
        AutoFetchConfig.station_id,
        AutoFetchConfig.enabled,
        AutoFetchConfig.source_type,
        AutoFetchConfig.url,
        AutoFetchConfig.interval_minutes,
        AutoFetchConfig.last_fetch
    ]

    column_searchable_list = [AutoFetchConfig.url]
    column_sortable_list = [
        AutoFetchConfig.id,
        AutoFetchConfig.station_id,
        AutoFetchConfig.enabled,
        AutoFetchConfig.last_fetch
    ]
    column_default_sort = [(AutoFetchConfig.station_id, False)]

    # Dettagli
    column_details_list = [
        AutoFetchConfig.id,
        AutoFetchConfig.station_id,
        AutoFetchConfig.station,
        AutoFetchConfig.enabled,
        AutoFetchConfig.source_type,
        AutoFetchConfig.url,
        AutoFetchConfig.interval_minutes,
        AutoFetchConfig.last_fetch,
        AutoFetchConfig.fetcher_options,
        AutoFetchConfig.created_at,
        AutoFetchConfig.updated_at
    ]

    # Form
    form_columns = [
        AutoFetchConfig.station,
        AutoFetchConfig.enabled,
        AutoFetchConfig.source_type,
        AutoFetchConfig.url,
        AutoFetchConfig.interval_minutes,
        AutoFetchConfig.fetcher_options
    ]

    # Labels italiani
    column_labels = {
        AutoFetchConfig.station: "Stazione",
        AutoFetchConfig.enabled: "Abilitato",
        AutoFetchConfig.source_type: "Tipo Parser",
        AutoFetchConfig.url: "URL",
        AutoFetchConfig.interval_minutes: "Intervallo (minuti)",
        AutoFetchConfig.last_fetch: "Ultimo Fetch",
        AutoFetchConfig.fetcher_options: "Opzioni Fetcher (JSON)",
        AutoFetchConfig.created_at: "Creato il",
        AutoFetchConfig.updated_at: "Aggiornato il"
    }

    # Widget custom - usa JSONField per gestire correttamente la serializzazione JSON
    form_overrides = {
        "fetcher_options": JSONField
    }

    form_args = {
        "fetcher_options": {
            "render_kw": {
                "rows": 5,
                "placeholder": '{\n  "weatherlink_api_secret": "your-secret-here"\n}'
            }
        }
    }

    def is_accessible(self, request: Request) -> bool:
        """ROOT e EDITOR possono accedere"""
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user
        return user.role in [UserRole.ROOT.value, UserRole.EDITOR.value]

    async def get_list_query(self, request: Request):
        """
        Filtra le configurazioni in base al ruolo:
        - ROOT: vede tutte le configurazioni
        - EDITOR: vede solo le configurazioni delle sue stazioni
        """
        query = select(AutoFetchConfig).join(Station)

        if hasattr(request.state, "user"):
            user = request.state.user

            # EDITOR vede solo le configurazioni delle sue stazioni
            if user.role == UserRole.EDITOR.value:
                station_ids = [s.id for s in user.stations]
                query = query.where(Station.id.in_(station_ids))

        return query

    def is_action_allowed(self, request: Request, name: str) -> bool:
        """
        Permessi per azioni:
        - ROOT: può fare tutto
        - EDITOR: può modificare solo le configurazioni delle sue stazioni
        """
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user

        # ROOT può fare tutto
        if user.role == UserRole.ROOT.value:
            return True

        # EDITOR può creare/modificare/eliminare per le sue stazioni
        if user.role == UserRole.EDITOR.value:
            return name in ["create", "edit", "delete", "detail"]

        return False


class ChangeLogAdmin(ModelView, model=ChangeLog):
    """Admin view per ChangeLog - ROOT e EDITOR possono gestire le modifiche"""

    name = "Modifica Hardware"
    name_plural = "Registro Modifiche"
    icon = "fa-solid fa-wrench"

    # Colonne da mostrare
    column_list = [
        ChangeLog.id,
        ChangeLog.station_id,
        ChangeLog.timestamp,
        ChangeLog.user,
        ChangeLog.action,
        ChangeLog.details
    ]

    column_searchable_list = [ChangeLog.user, ChangeLog.action, ChangeLog.details]
    column_sortable_list = [
        ChangeLog.id,
        ChangeLog.station_id,
        ChangeLog.timestamp,
        ChangeLog.action
    ]
    column_default_sort = [(ChangeLog.timestamp, True)]  # Più recenti per prime

    # Dettagli
    column_details_list = [
        ChangeLog.id,
        ChangeLog.station,
        ChangeLog.timestamp,
        ChangeLog.user,
        ChangeLog.action,
        ChangeLog.details
    ]

    # Form
    form_columns = [
        ChangeLog.station,
        ChangeLog.user,
        ChangeLog.action,
        ChangeLog.details
    ]

    # Labels italiani
    column_labels = {
        ChangeLog.station: "Stazione",
        ChangeLog.timestamp: "Data/Ora",
        ChangeLog.user: "Utente",
        ChangeLog.action: "Tipo Modifica",
        ChangeLog.details: "Dettagli"
    }

    # Widget custom per textarea
    form_overrides = {
        "details": TextAreaField
    }

    form_args = {
        "details": {
            "render_kw": {"rows": 5}
        }
    }

    def is_accessible(self, request: Request) -> bool:
        """ROOT e EDITOR possono accedere"""
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user
        return user.role in [UserRole.ROOT.value, UserRole.EDITOR.value]

    async def get_list_query(self, request: Request):
        """
        Filtra le modifiche in base al ruolo:
        - ROOT: vede tutte le modifiche
        - EDITOR: vede solo le modifiche delle sue stazioni
        """
        query = select(ChangeLog).join(Station)

        if hasattr(request.state, "user"):
            user = request.state.user

            # EDITOR vede solo le modifiche delle sue stazioni
            if user.role == UserRole.EDITOR.value:
                station_ids = [s.id for s in user.stations]
                query = query.where(Station.id.in_(station_ids))

        return query

    def is_action_allowed(self, request: Request, name: str) -> bool:
        """
        Permessi per azioni:
        - ROOT: può fare tutto
        - EDITOR: può creare/modificare/eliminare per le sue stazioni
        """
        if not hasattr(request.state, "user"):
            return False

        user = request.state.user

        # ROOT può fare tutto
        if user.role == UserRole.ROOT.value:
            return True

        # EDITOR può creare/modificare/eliminare per le sue stazioni
        if user.role == UserRole.EDITOR.value:
            return name in ["create", "edit", "delete", "detail"]

        return False
