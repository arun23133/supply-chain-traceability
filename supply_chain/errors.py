class TraceabilityError(Exception):
    status=400
class ValidationError(TraceabilityError): status=422
class NotFoundError(TraceabilityError): status=404
class ConflictError(TraceabilityError): status=409
class IntegrityError(TraceabilityError): status=409
