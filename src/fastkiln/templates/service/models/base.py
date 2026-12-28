from db.base import ModelBase, module_metadata


class Base(ModelBase):
    """The base of every model in this service."""

    __abstract__ = True
    metadata = module_metadata("app")
