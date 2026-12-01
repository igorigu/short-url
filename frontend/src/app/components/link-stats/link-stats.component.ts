import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { HttpErrorResponse } from '@angular/common/http';
import { CountItem, LinkStats, UrlService } from '../../services/url.service';
import { CopyBtnComponent } from '../copy-btn/copy-btn.component';
import { IconComponent, IconName } from '../icon/icon.component';
import { formatApiDate, formatDay, parseApiDate, relativeTime } from '../../utils/dates';
import { withoutProtocol } from '../../utils/urls';

interface Bar {
  label: string;
  tooltip: string;
  clicks: number;
  height: number;
  showLabel: boolean;
}

interface Breakdown {
  title: string;
  icon: IconName;
  items: CountItem[];
}

@Component({
  selector: 'app-link-stats',
  imports: [RouterLink, CopyBtnComponent, IconComponent],
  templateUrl: './link-stats.component.html',
  styleUrl: './link-stats.component.scss'
})
export class LinkStatsComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly urlService = inject(UrlService);

  readonly stats = signal<LinkStats | null>(null);
  readonly loading = signal(true);
  readonly error = signal<string | null>(null);

  readonly withoutProtocol = withoutProtocol;
  readonly formatApiDate = formatApiDate;

  private code = '';
  private key = '';

  readonly expiresLabel = computed(() => relativeTime(parseApiDate(this.stats()?.expiresAt)));
  readonly lastClickLabel = computed(() => relativeTime(parseApiDate(this.stats()?.lastClickAt)));

  readonly dayBars = computed<Bar[]>(() => {
    const days = this.stats()?.clicksByDay ?? [];
    const visitors = new Map(days.map(d => [d.date, d.visitors]));
    return this.toBars(
      days.map(d => ({ key: d.date, clicks: d.clicks })),
      key => formatDay(key).slice(0, 5),
      key => formatDay(key),
      Math.ceil(days.length / 10),
    ).map((bar, i) => {
      const people = visitors.get(days[i].date) ?? 0;
      return bar.clicks
        ? { ...bar, tooltip: `${bar.tooltip} · ${people} ${people === 1 ? 'pessoa' : 'pessoas'}` }
        : bar;
    });
  });

  get reportUrl(): string {
    return this.urlService.reportUrl(this.code, this.key);
  }

  get qrPngUrl(): string {
    return this.urlService.qrUrl(this.code, 'png', true);
  }

  readonly hourBars = computed<Bar[]>(() => this.toBars(
    (this.stats()?.clicksByHour ?? []).map(h => ({ key: String(h.hour), clicks: h.clicks })),
    key => `${key}h`,
    key => `${key}h às ${key}h59`,
    3,
    false,
  ));

  readonly dayMax = computed(() => Math.max(0, ...this.dayBars().map(b => b.clicks)));
  readonly hourMax = computed(() => Math.max(0, ...this.hourBars().map(b => b.clicks)));
  readonly showDayCounts = computed(() => this.dayBars().length <= 14);

  readonly breakdowns = computed<Breakdown[]>(() => {
    const s = this.stats();
    if (!s) {
      return [];
    }
    return [
      { title: 'Dispositivos', icon: 'smartphone', items: s.devices },
      { title: 'Navegadores', icon: 'globe', items: s.browsers },
      { title: 'Sistemas', icon: 'monitor', items: s.operatingSystems },
      { title: 'De onde vieram', icon: 'compass', items: s.referrers },
    ];
  });

  ngOnInit(): void {
    this.code = this.route.snapshot.paramMap.get('code') ?? '';
    this.key = this.route.snapshot.queryParamMap.get('key') ?? '';
    this.load();
  }

  load(): void {
    if (!this.key) {
      this.loading.set(false);
      this.error.set('Este endereço está sem a chave das estatísticas. Use o link completo que apareceu quando você criou o link curto.');
      return;
    }
    this.loading.set(true);
    this.error.set(null);
    this.urlService.getStats(this.code, this.key).subscribe({
      next: s => {
        this.stats.set(s);
        this.loading.set(false);
      },
      error: (err: HttpErrorResponse) => {
        this.loading.set(false);
        this.error.set(
          err.status === 404
            ? 'Não encontramos estatísticas para este link. A chave pode estar errada, ou o link expirou e já foi removido.'
            : 'Não foi possível carregar as estatísticas. Verifique sua conexão e tente de novo.'
        );
      },
    });
  }

  plural(n: number): string {
    return `${n.toLocaleString('pt-BR')} ${n === 1 ? 'clique' : 'cliques'}`;
  }

  formatNumber(n: number): string {
    return n.toLocaleString('pt-BR', { maximumFractionDigits: 1 });
  }

  private toBars(
    points: { key: string; clicks: number }[],
    label: (key: string) => string,
    tooltipLabel: (key: string) => string,
    labelEvery: number,
    labelLast = true,
  ): Bar[] {
    const max = Math.max(1, ...points.map(p => p.clicks));
    const every = Math.max(1, labelEvery);
    return points.map((p, i) => ({
      label: label(p.key),
      tooltip: `${tooltipLabel(p.key)}: ${this.plural(p.clicks)}`,
      clicks: p.clicks,
      height: (p.clicks / max) * 100,
      showLabel: i % every === 0 || (labelLast && i === points.length - 1 && i % every >= every / 2),
    }));
  }
}
