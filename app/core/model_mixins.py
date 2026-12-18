from sqlalchemy import Boolean, Column, false


class DemoDataMixin:
    is_demo = Column(Boolean, nullable=False, default=False, server_default=false())
