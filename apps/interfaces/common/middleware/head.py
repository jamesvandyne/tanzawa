class HeadMiddleware:
    """
    Remove the body from responses to HEAD requests.

    Django leaves this to the server, but uWSGI sends the body as is. The headers are kept, so they still
    describe what a GET would return. This must be the outermost middleware, as others (e.g. gzip) set headers
    based on the body.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.method == "HEAD":
            if response.streaming:
                # The original stream (e.g. an open file) is still closed with the response.
                response.streaming_content = []
            else:
                response.content = b""
        return response
