import type { ReactNode } from 'react';
import { Card, Center, Stack, Text, Title } from '@mantine/core';

export function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <Center py={{ base: 24, sm: 48 }}>
      <Card w="100%" maw={460} p={{ base: 'lg', sm: 32 }}>
        <Stack gap="lg">
          <Stack gap={4}>
            <Title order={1} fz={28}>
              {title}
            </Title>
            <Text c="dimmed">{subtitle}</Text>
          </Stack>
          {children}
          <Text ta="center" fz="sm">
            {footer}
          </Text>
        </Stack>
      </Card>
    </Center>
  );
}
