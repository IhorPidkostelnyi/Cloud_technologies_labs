resource "aws_vpc" "lab" {
  cidr_block           = "10.73.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true
  tags                 = { Name = local.name }
}

resource "aws_subnet" "private" {
  for_each = {
    a = "10.73.1.0/24"
    b = "10.73.2.0/24"
  }
  vpc_id            = aws_vpc.lab.id
  availability_zone = "${local.region}${each.key}"
  cidr_block        = each.value
  tags              = { Name = "${local.name}-private-${each.key}" }
}

resource "aws_route_table" "private" {
  vpc_id = aws_vpc.lab.id
  tags   = { Name = "${local.name}-private" }
}

resource "aws_route_table_association" "private" {
  for_each       = aws_subnet.private
  subnet_id      = each.value.id
  route_table_id = aws_route_table.private.id
}

resource "aws_vpc_endpoint" "gateway" {
  for_each          = toset(["dynamodb"])
  vpc_id            = aws_vpc.lab.id
  service_name      = "com.amazonaws.${local.region}.${each.key}"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.private.id]
  tags              = { Name = "${local.name}-${each.key}" }
}

resource "aws_security_group" "layer" {
  for_each    = toset(["lambda", "proxy", "database"])
  name        = "${local.name}-${each.key}"
  description = "Lab 3 ${each.key}"
  vpc_id      = aws_vpc.lab.id
}

resource "aws_vpc_security_group_ingress_rule" "postgres" {
  for_each          = { proxy = "lambda", database = "proxy" }
  security_group_id = aws_security_group.layer[each.key].id

  referenced_security_group_id = aws_security_group.layer[each.value].id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

resource "aws_vpc_security_group_egress_rule" "postgres" {
  for_each          = { lambda = "proxy", proxy = "database" }
  security_group_id = aws_security_group.layer[each.key].id

  referenced_security_group_id = aws_security_group.layer[each.value].id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}

resource "aws_vpc_security_group_egress_rule" "dynamodb" {
  security_group_id = aws_security_group.layer["lambda"].id
  prefix_list_id    = aws_vpc_endpoint.gateway["dynamodb"].prefix_list_id
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
}
