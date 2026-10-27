import { useState } from 'react';
import { Alert, Badge, Button, Card, Group, List, Stack, Text, Textarea, ThemeIcon, Title } from '@mantine/core';
import {
  IconAlertTriangle,
  IconCheck,
  IconInfoCircle,
  IconSparkles,
  IconWand,
  IconArrowRight,
  IconPlugConnectedX,
} from '@tabler/icons-react';
import { ApiError, errorText } from '../../api/client';
import { useParseText } from '../../api/queries/profiles';
import type { ParseResult } from '../../api/types';
import { ActionError } from '../../components/states';
import { describeRecognized } from './describe';

const EXAMPLE =
  'Хотим в июле на море вдвоём с ребёнком на 7 ночей, бюджет около 2500 долларов, без визы и перелёт не дольше 5 часов. Любим аквапарки, тёплое море и немного истории.';

export function TextStep({
  aiDown,
  onApply,
  onSkip,
}: {
  aiDown: boolean;
  onApply: (result: ParseResult) => void;
  onSkip: () => void;
}) {
  const [text, setText] = useState('');
  const parse = useParseText();
  const result = parse.data;
  const tooShort = text.trim().length < 10;
  const unavailable = parse.error instanceof ApiError && parse.error.status === 503;

  return (
    <Stack gap="lg">
      <Stack gap={4}>
        <Title order={2}>Опишите поездку своими словами</Title>
        <Text c="dimmed">
          Необязательный шаг. Интеллектуальный сервис разберёт описание и заполнит анкету — вы проверите и поправите
          результат на следующих шагах.
        </Text>
      </Stack>

      {aiDown && (
        <Alert color="amber" variant="light" icon={<IconPlugConnectedX size={20} />} title="Интеллектуальный сервис сейчас недоступен">
          Разбор текста может работать в упрощённом режиме или не работать вовсе. Анкета и подбор доступны — заполните шаги вручную.
        </Alert>
      )}

      <Textarea
        label="Описание поездки"
        description="От 10 до 1000 символов: когда, с кем, на сколько, бюджет, что хочется увидеть"
        placeholder={EXAMPLE}
        autosize
        minRows={4}
        maxRows={10}
        maxLength={1000}
        value={text}
        onChange={(e) => setText(e.currentTarget.value)}
      />
      <Group justify="space-between">
        <Group gap="sm">
          <Button leftSection={<IconWand size={18} />} onClick={() => parse.mutate(text.trim())} loading={parse.isPending} disabled={tooShort}>
            Разобрать
          </Button>
          <Button variant="subtle" onClick={() => setText(EXAMPLE)}>
            Подставить пример
          </Button>
        </Group>
        <Text fz="sm" c="dimmed">
          {text.length} / 1000
        </Text>
      </Group>

      {unavailable ? (
        <Alert color="amber" variant="light" icon={<IconPlugConnectedX size={20} />} title="Разбор текста недоступен">
          {errorText(parse.error)}. Заполните анкету вручную — подбор работает и без этого шага.
        </Alert>
      ) : (
        <ActionError error={parse.error} />
      )}

      {result && (
        <Card withBorder shadow="none" style={{ borderColor: 'var(--c-amber)' }}>
          <Stack gap="md">
            <Group gap="sm" wrap="nowrap" align="flex-start">
              <ThemeIcon color="amber" variant="light" size={36} radius="xl">
                <IconSparkles size={20} />
              </ThemeIcon>
              <Stack gap={2}>
                <Title order={3}>Мы поняли ваш запрос так — проверьте и поправьте при необходимости</Title>
                <Group gap={6}>
                  <Badge variant="light" color={result.mode === 'llm' ? 'green' : 'amber'} tt="none">
                    {result.mode === 'llm' ? 'Разобрано языковой моделью' : 'Упрощённый разбор по ключевым словам'}
                  </Badge>
                </Group>
              </Stack>
            </Group>

            {result.warning && (
              <Alert color="amber" variant="light" icon={<IconAlertTriangle size={20} />}>
                {result.warning}
              </Alert>
            )}

            {result.recognized.length === 0 ? (
              <Text c="dimmed">Ничего распознать не удалось. Попробуйте описать поездку подробнее или заполните анкету вручную.</Text>
            ) : (
              <Stack gap={6}>
                <Text fw={700}>Распознано ({result.recognized.length}):</Text>
                {result.recognized.map((path) => {
                  const d = describeRecognized(path, result.draft);
                  return (
                    <Group key={path} gap="sm" wrap="nowrap" align="flex-start" px="sm" py={6} style={{ background: 'rgba(245, 221, 97, .35)', borderRadius: 8 }}>
                      <IconCheck size={18} color="var(--c-success)" style={{ flexShrink: 0, marginTop: 2 }} aria-label="распознано" />
                      <Text fz="sm">
                        <b>{d.label}:</b> {d.value}
                      </Text>
                    </Group>
                  );
                })}
              </Stack>
            )}

            {result.notes.length > 0 && (
              <Stack gap={4}>
                <Group gap={6}>
                  <IconInfoCircle size={18} color="var(--c-ink-muted)" />
                  <Text fw={700} fz="sm">
                    Пояснения
                  </Text>
                </Group>
                <List size="sm" c="dimmed" spacing={2}>
                  {result.notes.map((n) => (
                    <List.Item key={n}>{n}</List.Item>
                  ))}
                </List>
              </Stack>
            )}

            <Group>
              <Button leftSection={<IconCheck size={18} />} onClick={() => onApply(result)} disabled={result.recognized.length === 0}>
                Применить к анкете
              </Button>
              <Button variant="subtle" onClick={() => parse.reset()}>
                Отменить
              </Button>
            </Group>
          </Stack>
        </Card>
      )}

      <Group justify="flex-end">
        <Button variant="light" rightSection={<IconArrowRight size={18} />} onClick={onSkip}>
          {result ? 'Перейти к анкете без изменений' : 'Пропустить и заполнить анкету'}
        </Button>
      </Group>
    </Stack>
  );
}
