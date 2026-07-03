"""Text query tokeniser and recursive-descent parser for the api-gateway search DSL."""
import re


def tokenize_text_query(expression: str):
    """Tokenise *expression* into a list of (kind, value) tuples."""
    token_specification = [
        ('PAREN_OPEN',  r'\('),
        ('PAREN_CLOSE', r'\)'),
        ('AND',         r'&&|&|\bAND\b'),
        ('OR',          r'\|\||\||\bOR\b'),
        ('NOT',         r'!|\bNOT\b'),
        ('NEAR',        r'\bNEAR\b'),
        ('NOTIN',       r'\bNOTIN\b'),
        # Operand: optional modifier/speaker prefix or metadata field, followed by either quotes or non-whitespace characters
        ('OPERAND',     r'(?:\w+:|[AC]:|\[START(?::\d+)?\]|\[END(?::\d+)?\]|[+-])?(?:"[^"]*"|[^\s()&|]+)'),
        ('WS',          r'\s+'),
        ('MISMATCH',    r'.'),
    ]
    tok_regex = '|'.join(f'(?P<{name}>{pattern})' for name, pattern in token_specification)
    tokens = []
    for mo in re.finditer(tok_regex, expression, flags=re.IGNORECASE):
        kind = mo.lastgroup
        value = mo.group()
        if kind == 'WS':
            continue
        if kind == 'MISMATCH':
            raise ValueError(f'Unexpected character {value!r} in text query')
        tokens.append((kind, value))
    return tokens

class TextQueryParser:
    """
    Parser for text queries with precedence:
    OR (lowest)
    AND / Implicit AND
    NEAR / NOTIN
    NOT (unary)
    PRIMARY (parentheses, operand)
    """
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        """Return the current token without consuming it, or None at end of input."""
        if self.pos < len(self.tokens):
            return self.tokens[self.pos]
        return None

    def match(self, kind):
        """Consume and return the current token if it matches *kind*, else return None."""
        t = self.peek()
        if t and t[0] == kind:
            self.pos += 1
            return t
        return None

    def parse(self):
        """Parse the full token stream and return the AST root node."""
        if not self.tokens:
            return None
        res = self.parse_or()
        if self.pos < len(self.tokens):
            raise ValueError(f'Unexpected token {self.tokens[self.pos][1]!r}. Missing operator?')
        return res

    def parse_or(self):
        """Parse an OR-level expression."""
        node = self.parse_and()
        while True:
            op = self.match('OR')
            if not op:
                break
            right = self.parse_and()
            node = {'type': 'OR', 'left': node, 'right': right}
        return node

    def parse_and(self):
        """Parse an AND-level expression (explicit and implicit AND)."""
        node = self.parse_near_notin()
        while True:
            # Explicit AND
            if self.match('AND'):
                right = self.parse_near_notin()
                node = {'type': 'AND', 'left': node, 'right': right}
            # Implicit AND: if next token is NOT, PAREN_OPEN, or OPERAND, it is an implicit AND
            else:
                next_t = self.peek()
                if next_t and next_t[0] in ('NOT', 'PAREN_OPEN', 'OPERAND'):
                    right = self.parse_near_notin()
                    node = {'type': 'AND', 'left': node, 'right': right}
                else:
                    break
        return node

    def parse_near_notin(self):
        """Parse a NEAR/NOTIN-level expression."""
        node = self.parse_not()
        while True:
            op = self.match('NEAR') or self.match('NOTIN')
            if not op:
                break
            right = self.parse_not()
            node = {'type': op[0], 'left': node, 'right': right}
        return node

    def parse_not(self):
        """Parse a unary NOT expression."""
        if self.match('NOT'):
            operand = self.parse_not()
            return {'type': 'NOT', 'operand': operand}
        return self.parse_primary()

    def parse_primary(self):
        """Parse a parenthesised sub-expression or a leaf operand token."""
        if self.match('PAREN_OPEN'):
            node = self.parse_or()
            if not self.match('PAREN_CLOSE'):
                raise ValueError('Unmatched open parenthesis')
            return node

        op = self.match('OPERAND')
        if op:
            return {'type': 'OPERAND', 'value': op[1]}

        t = self.peek()
        if t:
            raise ValueError(f'Unexpected token {t[1]!r} when expecting operand or parenthesis')
        raise ValueError('Unexpected end of expression')

def parse_text_query_ast(query_str: str):
    """Parse *query_str* into an AST dict; return None for blank input."""
    if not query_str or not query_str.strip():
        return None
    tokens = tokenize_text_query(query_str.strip())
    parser = TextQueryParser(tokens)
    return parser.parse()
