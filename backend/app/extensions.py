from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
db=SQLAlchemy()
migrate=Migrate()
jwt=JWTManager()

from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
limiter=Limiter(key_func=get_remote_address,default_limits=['300 per hour'])
